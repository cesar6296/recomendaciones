import os
import re
import shutil
import string
import sys
import tempfile
from pathlib import Path

import nltk
from nltk.corpus import stopwords
from pyspark import StorageLevel
from pyspark.sql import SparkSession, functions as F
from pyspark.sql.types import FloatType, ArrayType, StructType, StructField, StringType
from pyspark.ml import Pipeline

from pyspark.ml.feature import (
    RegexTokenizer,
    StopWordsRemover,
    CountVectorizer,
    IDF,
    Normalizer,
)


def obtener_stopwords_ingles() -> list[str]:
    """Descarga (si hace falta) y regresa la lista de stopwords en inglés de NLTK."""
    try:
        return stopwords.words("english")
    except LookupError:
        nltk.download("stopwords", quiet=True)
        return stopwords.words("english")


def calcular_vectores_y_similitudes(
    carpeta_libros: str = "Books",
    carpeta_pesos: str = "vectores_pesos",
    carpeta_similitudes: str = "similitudes",
    top_palabras_por_libro: int = 50,
    progress_callback=None,
) -> tuple[int, int]:
    """Calcula en PySpark los vectores de pesos TF-IDF y la matriz de similitudes.

    Reglas aplicadas según las instrucciones:
    - Limpieza de puntuación usando `string.punctuation`.
    - Eliminación de stopwords en inglés usando `nltk`.
    - Vectorización TF-IDF + Normalización L2 en PySpark.
    - Similitud coseno mediante `crossJoin` y UDF.
    - Guarda los vectores de pesos (`vectores_pesos/`) y la matriz de similitudes (`similitudes/`) en disco.

    Returns
    -------
    tuple[int, int]
        (cantidad de libros procesados, cantidad de pares de similitud guardados)
    """
    def reportar(progreso: int, mensaje: str) -> None:
        if progress_callback is not None:
            progress_callback(progreso, mensaje)

    def limpiar_salida(ruta: str | Path) -> None:
        if os.path.exists(ruta):
            shutil.rmtree(ruta)

    def configurar_java() -> None:
        if os.environ.get("JAVA_HOME"):
            return
        java = shutil.which("java")
        if java is None:
            return
        # No convertir `/usr/bin/java` en JAVA_HOME=/usr: en macOS puede ser
        # un lanzador del sistema y Spark funciona mejor usando `java` del PATH.
        candidato = Path(os.path.realpath(java)).parent.parent
        if (
            (candidato / "release").exists()
            and (
                (candidato / "bin" / "java").exists()
                or (candidato / "bin" / "java.exe").exists()
            )
        ):
            os.environ["JAVA_HOME"] = str(candidato)

    # Spark escribe primero en una carpeta temporal fuera del proyecto. Así
    # Finder/macOS no puede introducir .DS_Store o ._DS_Store en la salida
    # intermedia mientras Hadoop intenta hacer el commit de los CSV.
    temp_root = Path(tempfile.mkdtemp(prefix="recomendador-spark-"))
    temp_pesos = temp_root / "vectores_pesos"
    temp_similitudes = temp_root / "similitudes"
    for ruta in [
        carpeta_pesos,
        carpeta_similitudes,
        f"{carpeta_pesos}.__tmp__",
        f"{carpeta_similitudes}.__tmp__",
    ]:
        limpiar_salida(ruta)

    configurar_java()
    reportar(5, "Iniciando Spark y leyendo los libros...")
    # Evita que Spark se quede esperando una resolución de hostname local,
    # especialmente en macOS y Windows cuando se ejecuta fuera de un clúster.
    os.environ.setdefault("SPARK_LOCAL_IP", "127.0.0.1")
    os.environ.setdefault("SPARK_LOCAL_HOSTNAME", "localhost")
    os.environ["PYSPARK_PYTHON"] = sys.executable
    os.environ["PYSPARK_DRIVER_PYTHON"] = sys.executable

    spark = (
        SparkSession.builder.appName("RecomendadorLibros")
        .master("local[*]")
        .config("spark.driver.host", "127.0.0.1")
        .config("spark.driver.bindAddress", "127.0.0.1")
        .config(
            "spark.sql.shuffle.partitions",
            str(min(64, max(8, (os.cpu_count() or 2) * 2))),
        )
        .config(
            "spark.default.parallelism",
            str(min(64, max(8, (os.cpu_count() or 2) * 2))),
        )
        .config("spark.python.worker.reuse", "true")
        .config("spark.hadoop.mapreduce.fileoutputcommitter.algorithm.version", "2")
        .config("spark.pyspark.python", sys.executable)
        .config("spark.pyspark.driver.python", sys.executable)
        .getOrCreate()
    )
    spark.sparkContext.setLogLevel("WARN")

    vectores = None
    try:
        ruta_libros = Path(carpeta_libros).resolve()
        patron_libros = f"{ruta_libros.as_uri()}/*.txt"
        min_particiones = min(32, max(4, os.cpu_count() or 2))
        rdd = spark.sparkContext.wholeTextFiles(
            patron_libros, minPartitions=min_particiones
        )
        libros = (
            rdd.toDF(["ruta", "texto"])
            .withColumn("doc", F.regexp_extract("ruta", r"([^/]+)\.txt$", 1))
            .select("doc", "texto")
            .where(F.length(F.trim("texto")) > 0)
        )

        total_libros = libros.count()
        if total_libros == 0:
            return 0, 0
        reportar(15, f"Se encontraron {total_libros} libros. Limpiando el texto...")

        # 1. Quitar encabezado y pie de licencia de Gutenberg
        patron_gutenberg = (
            r"(?s)\*\*\* ?START OF (?:THE|THIS) PROJECT GUTENBERG EBOOK"
            r".*?\*\*\*(.*?)\*\*\* ?END OF (?:THE|THIS) PROJECT GUTENBERG EBOOK"
        )
        cuerpo = F.regexp_extract("texto", patron_gutenberg, 1)
        libros_limpios = libros.withColumn(
            "texto",
            F.when(F.length(cuerpo) > 0, cuerpo).otherwise(F.col("texto")),
        )

        # 2. Eliminar signos de puntuación usando string.punctuation y pasar a minúsculas
        patron_puntuacion = "[" + re.escape(string.punctuation) + "]"
        libros_limpios = libros_limpios.withColumn(
            "texto",
            F.lower(F.regexp_replace("texto", patron_puntuacion, " ")),
        )

        # 3. Pipeline TF-IDF con stopwords de NLTK
        lista_stopwords = obtener_stopwords_ingles()
        reportar(25, "Eliminando puntuación y stopwords en inglés...")
        tokenizer = RegexTokenizer(
            inputCol="texto", outputCol="tokens", pattern=r"\s+", minTokenLength=3
        )
        remover = StopWordsRemover(
            inputCol="tokens", outputCol="palabras", stopWords=lista_stopwords
        )
        cv = CountVectorizer(
            inputCol="palabras", outputCol="tf", vocabSize=20000, minDF=2.0
        )
        idf = IDF(inputCol="tf", outputCol="tfidf")
        norm = Normalizer(inputCol="tfidf", outputCol="vec", p=2.0)

        pipeline = Pipeline(stages=[tokenizer, remover, cv, idf, norm])
        modelo = pipeline.fit(libros_limpios)
        vectores = modelo.transform(libros_limpios).select("doc", "vec").persist(
            StorageLevel.MEMORY_AND_DISK
        )
        reportar(55, "Vectores TF-IDF calculados. Guardando pesos...")

        # Vocabulario aprendido por CountVectorizer para extraer palabras representativas
        vocabulario = modelo.stages[2].vocabulary
        bc_vocab = spark.sparkContext.broadcast(vocabulario)

        esquema_palabras = ArrayType(
            StructType(
                [
                    StructField("palabra", StringType(), False),
                    StructField("peso", FloatType(), False),
                ]
            )
        )

        @F.udf(esquema_palabras)
        def extraer_top_palabras(vec):
            vocab = bc_vocab.value
            pares = [
                (vocab[int(idx)], float(val))
                for idx, val in zip(vec.indices, vec.values)
            ]
            pares.sort(key=lambda x: x[1], reverse=True)
            return pares[:top_palabras_por_libro]

        # Guardar vectores de pesos (top palabras por libro) en disco duro
        df_pesos = (
            vectores.withColumn("top", F.explode(extraer_top_palabras("vec")))
            .select(
                "doc",
                F.col("top.palabra").alias("palabra"),
                F.col("top.peso").alias("peso"),
            )
        )
        df_pesos.coalesce(1).write.mode("overwrite").csv(
            str(temp_pesos), header=True
        )
        reportar(70, "Pesos guardados. Calculando similitud coseno...")

        # 4. Calcular matriz de similitudes (similitud coseno = producto punto)
        @F.udf(FloatType())
        def coseno(a, b):
            return float(a.dot(b))

        a = vectores.select(F.col("doc").alias("libro_a"), F.col("vec").alias("vec_a"))
        b = vectores.select(F.col("doc").alias("libro_b"), F.col("vec").alias("vec_b"))

        sims = (
            a.crossJoin(b)
            .filter("libro_a != libro_b")
            .withColumn("similitud", coseno("vec_a", "vec_b"))
            .select("libro_a", "libro_b", "similitud")
        )

        # Cada libro se compara con los demás; no hace falta materializar la
        # matriz completa en memoria solo para contarla antes de escribirla.
        total_pares = total_libros * (total_libros - 1)
        reportar(88, f"Se calcularon {total_pares} pares. Guardando la matriz...")
        sims.coalesce(1).write.mode("overwrite").csv(
            str(temp_similitudes), header=True
        )

        os.replace(temp_pesos, carpeta_pesos)
        os.replace(temp_similitudes, carpeta_similitudes)
        reportar(98, "Matriz de similitudes guardada correctamente.")

        return total_libros, total_pares
    finally:
        # Spark libera las cachés al detener la sesión. No llamamos a
        # `unpersist()` aquí porque, si la JVM ya terminó por un error, Spark
        # 4.x puede lanzar un NullPointerException durante esa limpieza y
        # ocultar la excepción original del cálculo.
        try:
            spark.catalog.clearCache()
        except Exception:
            pass
        try:
            spark.stop()
        except Exception:
            pass
        shutil.rmtree(temp_root, ignore_errors=True)
