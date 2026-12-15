
import errno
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
from pyspark.sql.types import FloatType
from pyspark.sql.window import Window


def obtener_stopwords_ingles() -> list[str]:
    """Obtiene las palabras vacías en inglés."""
    try:
        return stopwords.words("english")
    except LookupError:
        nltk.download("stopwords", quiet=True)
        return stopwords.words("english")


def calcular_vectores_y_similitudes(
    carpeta_libros="Books",
    carpeta_pesos="vectores_pesos",
    carpeta_similitudes="similitudes",
    top_palabras_por_libro=50,
    progress_callback=None,
):
    """
    Implementación manual de TF-IDF y similitud del coseno
    mediante operaciones distribuidas de PySpark.

    TF = frecuencia del término / total de términos del documento
    DF = cantidad de documentos donde aparece el término
    IDF = log(N / DF)
    TF-IDF = TF * IDF
    Normalización L2 = peso / raíz de suma de cuadrados
    Coseno = producto punto de vectores normalizados
    """

    def reportar(progreso, mensaje):
        if progress_callback:
            progress_callback(progreso, mensaje)

    def limpiar_salida(ruta):
        if os.path.exists(ruta):
            shutil.rmtree(ruta)

    def reemplazar_salida(origen, destino):
        """Mueve una salida, incluso si origen y destino estan en discos distintos."""
        try:
            os.replace(origen, destino)
        except OSError as exc:
            if exc.errno != errno.EXDEV:
                raise

            destino_path = Path(destino)
            if destino_path.exists():
                shutil.rmtree(destino_path)
            shutil.move(origen, destino)

    def configurar_java():
        if os.environ.get("JAVA_HOME"):
            return

        java = shutil.which("java")
        if java is None:
            return

        candidato = Path(os.path.realpath(java)).parent.parent

        if (
            (candidato / "release").exists()
            and (
                (candidato / "bin" / "java").exists()
                or (candidato / "bin" / "java.exe").exists()
            )
        ):
            os.environ["JAVA_HOME"] = str(candidato)

    temp_root = Path(tempfile.mkdtemp(prefix="recomendador-spark-"))
    temp_pesos = temp_root / "vectores_pesos"
    temp_similitudes = temp_root / "similitudes"

    for ruta in (
        carpeta_pesos,
        carpeta_similitudes,
        f"{carpeta_pesos}.__tmp__",
        f"{carpeta_similitudes}.__tmp__",
    ):
        limpiar_salida(ruta)

    configurar_java()

    reportar(5, "Iniciando Spark y leyendo libros...")

    os.environ.setdefault("SPARK_LOCAL_IP", "127.0.0.1")
    os.environ.setdefault("SPARK_LOCAL_HOSTNAME", "localhost")
    os.environ["PYSPARK_PYTHON"] = sys.executable
    os.environ["PYSPARK_DRIVER_PYTHON"] = sys.executable

    spark = (
        SparkSession.builder
        .appName("RecomendadorLibros")
        .master("local[*]")
        .config(
            "spark.driver.memory",
            os.environ.get("SPARK_DRIVER_MEMORY", "2g"),
        )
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
        .config(
            "spark.hadoop.mapreduce.fileoutputcommitter.algorithm.version",
            "2",
        )
        .config("spark.pyspark.python", sys.executable)
        .config("spark.pyspark.driver.python", sys.executable)
        .getOrCreate()
    )

    spark.sparkContext.setLogLevel("WARN")

    try:
        ruta_libros = Path(carpeta_libros).resolve()
        patron_libros = f"{ruta_libros.as_uri()}/*.txt"

        rdd = spark.sparkContext.wholeTextFiles(
            patron_libros,
            minPartitions=min(32, max(4, os.cpu_count() or 2)),
        )

        libros = (
            rdd.toDF(["ruta", "texto"])
            .withColumn(
                "doc",
                F.regexp_extract("ruta", r"([^/]+)\.txt$", 1),
            )
            .select("doc", "texto")
            .where(F.length(F.trim("texto")) > 0)
        )

        total_libros = libros.count()

        if total_libros == 0:
            return 0, 0

        reportar(15, f"Se encontraron {total_libros} libros.")

        # 1. Eliminar encabezados y pies de Project Gutenberg.

        patron_gutenberg = (
            r"(?s)\*\*\* ?START OF (?:THE|THIS) PROJECT GUTENBERG EBOOK"
            r".*?\*\*\*(.*?)\*\*\* ?END OF (?:THE|THIS) PROJECT GUTENBERG EBOOK"
        )

        cuerpo = F.regexp_extract("texto", patron_gutenberg, 1)

        libros_limpios = libros.withColumn(
            "texto",
            F.when(
                F.length(cuerpo) > 0,
                cuerpo,
            ).otherwise(F.col("texto")),
        )

        # 2. Eliminar puntuación y convertir a minúsculas.

        patron_puntuacion = "[" + re.escape(string.punctuation) + "]"

        libros_limpios = libros_limpios.withColumn(
            "texto",
            F.lower(
                F.regexp_replace(
                    "texto",
                    patron_puntuacion,
                    " ",
                )
            ),
        )

        # 3. Tokenización y eliminación manual de stopwords.

        lista_stopwords = obtener_stopwords_ingles()

        stopwords_df = spark.createDataFrame(
            [(palabra,) for palabra in lista_stopwords],
            ["palabra"],
        )

        reportar(25, "Tokenizando textos y eliminando stopwords...")

        tokens = (
            libros_limpios
            .select(
                "doc",
                F.explode(
                    F.split(F.col("texto"), r"\s+")
                ).alias("palabra"),
            )
            .where(
                (F.length("palabra") >= 3)
                & (F.col("palabra") != "")
            )
            .join(
                F.broadcast(stopwords_df),
                on="palabra",
                how="left_anti",
            )
        )

        # 4. Calcular TF manualmente.

        frecuencias = (
            tokens
            .groupBy("doc", "palabra")
            .agg(
                F.count(F.lit(1)).alias("frecuencia")
            )
        )

        totales_documento = (
            tokens
            .groupBy("doc")
            .agg(
                F.count(F.lit(1)).alias("total_terminos")
            )
        )

        tf = (
            frecuencias
            .join(totales_documento, on="doc")
            .withColumn(
                "tf",
                F.col("frecuencia").cast("double")
                / F.col("total_terminos").cast("double"),
            )
            .select("doc", "palabra", "tf")
        )

        # 5. Calcular DF e IDF manualmente.

        df_terminos = (
            frecuencias
            .groupBy("palabra")
            .agg(
                F.countDistinct("doc").alias("df")
            )
        )

        idf = df_terminos.withColumn(
            "idf",
            F.log(
                F.lit(float(total_libros))
                / F.col("df").cast("double")
            ),
        ).select("palabra", "idf")

        # 6. Calcular TF-IDF mediante multiplicación manual.

        pesos = (
            tf
            .join(idf, on="palabra")
            .withColumn(
                "peso_sin_normalizar",
                F.col("tf") * F.col("idf"),
            )
            .select(
                "doc",
                "palabra",
                "peso_sin_normalizar",
            )
        )

        # 7. Normalización L2 manual.

        normas = (
            pesos
            .groupBy("doc")
            .agg(
                F.sqrt(
                    F.sum(
                        F.pow("peso_sin_normalizar", 2)
                    )
                ).alias("norma_l2")
            )
        )

        pesos_normalizados = (
            pesos
            .join(normas, on="doc")
            .withColumn(
                "peso",
                F.when(
                    F.col("norma_l2") > 0,
                    F.col("peso_sin_normalizar")
                    / F.col("norma_l2"),
                ).otherwise(F.lit(0.0)),
            )
            .select("doc", "palabra", "peso")
            .persist(StorageLevel.MEMORY_AND_DISK)
        )

        reportar(55, "TF-IDF calculado manualmente. Guardando pesos...")

        # 8. Guardar las palabras con mayor peso por libro.

        ventana = (
            Window
            .partitionBy("doc")
            .orderBy(
                F.col("peso").desc(),
                F.col("palabra").asc(),
            )
        )

        df_pesos = (
            pesos_normalizados
            .withColumn(
                "posicion",
                F.row_number().over(ventana),
            )
            .where(
                F.col("posicion") <= int(top_palabras_por_libro)
            )
            .select(
                "doc",
                "palabra",
                F.col("peso").cast("float").alias("peso"),
            )
        )

        df_pesos.coalesce(1).write.mode("overwrite").csv(
            str(temp_pesos),
            header=True,
        )

        # 9. Calcular la similitud del coseno sin construir mapas gigantes.
        #
        # Los pesos ya estan normalizados con L2. Por eso el coseno es el
        # producto punto de los pesos de las palabras compartidas. Se hace
        # un join por palabra y Spark calcula la suma distribuida; no se
        # serializa el vector completo de cada libro dentro de una UDF Python.

        reportar(72, "Calculando similitud del coseno...")

        pesos_a = pesos_normalizados.select(
            F.col("doc").alias("libro_a"),
            F.col("palabra"),
            F.col("peso").cast("double").alias("peso_a"),
        )

        pesos_b = pesos_normalizados.select(
            F.col("doc").alias("libro_b"),
            F.col("palabra"),
            F.col("peso").cast("double").alias("peso_b"),
        )

        productos_por_palabra = (
            pesos_a
            .join(pesos_b, on="palabra", how="inner")
            .where(F.col("libro_a") != F.col("libro_b"))
            .withColumn(
                "producto",
                F.col("peso_a") * F.col("peso_b"),
            )
            .groupBy("libro_a", "libro_b")
            .agg(
                F.sum("producto")
                .cast("float")
                .alias("similitud")
            )
        )

        documentos = pesos_normalizados.select("doc").distinct()
        pares = (
            documentos.select(F.col("doc").alias("libro_a"))
            .crossJoin(documentos.select(F.col("doc").alias("libro_b")))
            .where(F.col("libro_a") != F.col("libro_b"))
        )

        sims = (
            pares
            .join(productos_por_palabra, on=["libro_a", "libro_b"], how="left")
            .withColumn(
                "similitud",
                F.coalesce(F.col("similitud"), F.lit(0.0)).cast("float"),
            )
            .select("libro_a", "libro_b", "similitud")
        )

        total_pares = total_libros * (total_libros - 1)

        reportar(88, "Guardando matriz de similitudes...")

        sims.coalesce(1).write.mode("overwrite").csv(
            str(temp_similitudes),
            header=True,
        )

        reemplazar_salida(temp_pesos, carpeta_pesos)
        reemplazar_salida(temp_similitudes, carpeta_similitudes)

        reportar(98, "Proceso terminado correctamente.")

        return total_libros, total_pares

    finally:
        try:
            spark.catalog.clearCache()
        except Exception:
            pass

        try:
            spark.stop()
        except Exception:
            pass

        shutil.rmtree(temp_root, ignore_errors=True)
