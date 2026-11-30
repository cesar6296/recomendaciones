# Recomendador de Libros con PySpark (Top 100 de Project Gutenberg)

Este proyecto implementa un sistema distribuido de recomendación de libros basado en contenido (Content-Based Recommendation) utilizando el Top 100 de libros de Project Gutenberg, desarrollado con **PySpark**, **TF-IDF**, **Similitud Coseno** y una interfaz interactiva en **Streamlit**.

---

## 📚 Relación con los Notebooks y Conceptos de Clase

El proyecto integra y consolida cada uno de los temas vistos a lo largo de la materia de **Sistemas Distribuidos**:

### 1. `testConfig.ipynb` y `createRDD.ipynb`
* **Lo que se vio en clase:** Configuración inicial del entorno de Spark, creación de contextos con `SparkContext('local[*]')` y comprensión de la arquitectura distribuida/hilos en local.
* **Dónde está en el proyecto:** Al inicio de `Recomendador.ipynb`, configurando la sesión con `SparkSession.builder.appName("Recomendador").master('local[*]')`, aprovechando todos los núcleos de la máquina.

### 2. `DocumentSimiilarity.ipynb`
* **Lo que se vio en clase:** Lectura distribuida de archivos de texto completos desde disco mediante `sc.wholeTextFiles(...)`.
* **Dónde está en el proyecto:** En la carga paralela de todos los libros del Top 100 con `spark.sparkContext.wholeTextFiles("Books/*.txt")`, convirtiendo directamente los archivos leídos en un RDD de pares clave-valor `(ruta, contenido)`.

### 3. `createDataframe.ipynb`
* **Lo que se vio en clase:** Creación y transformación de DataFrames a partir de RDDs (`.toDF(...)`), esquematización con columnas nombradas, proyección con `.select()` y generación de nuevas columnas con `.withColumn()`.
* **Dónde está en el proyecto:** En la estructuración del corpus:
  ```python
  libros = (rdd.toDF(['ruta', 'texto'])
               .withColumn('doc', F.regexp_extract('ruta', r'([^/]+)\.txt$', 1))
               .select('doc', 'texto'))
  ```

### 4. `map.ipynb`, `MoreOnRDD.ipynb` y `wordCount.ipynb`
* **Lo que se vio en clase:** Procesamiento de texto, conteo de palabras, transformación funcional con `map`/`flatMap`, limpieza mediante expresiones regulares y eliminación de signos y caracteres no alfabéticos.
* **Dónde está en el proyecto:** En la etapa de preprocesamiento y limpieza: eliminación de metadatos de licencias de Gutenberg y estandarización a minúsculas solo con caracteres alfabéticos usando `regexp_replace` y `lower`:
  ```python
  F.lower(F.regexp_replace('texto', r'[^\p{L}\s]', ' '))
  ```

### 5. `Freq_dataframe.ipynb`
* **Lo que se vio en clase:**
  - Concepto teórico de **TF (Term Frequency)** y la necesidad de normalizar vectores de texto.
  - Creación de funciones definidas por el usuario (**UDFs**) con `@F.udf(FloatType())` para operar fila por fila sobre columnas distribuidas.
  - Relacionar documentos y comparar frecuencias relativas.
* **Dónde está en el proyecto:**
  - El cálculo formal y escalable de **TF-IDF normalizado (L2)** mediante el pipeline de `pyspark.ml` (`RegexTokenizer` ➔ `StopWordsRemover` ➔ `CountVectorizer` ➔ `IDF` ➔ `Normalizer`).
  - La función UDF `@F.udf(FloatType())` para calcular el producto punto (Similitud Coseno) entre cada par de vectores normalizados:
    ```python
    @F.udf(FloatType())
    def coseno(a, b):
        return float(a.dot(b))
    ```
  - El uso de `crossJoin()` para cruzar todos los libros contra todos (100 × 100), descartar la diagonal (`libro_a != libro_b`) y rankear las mayores similitudes.

---

## 📋 Requisitos previos

- **macOS** (compatible con procesadores Apple Silicon e Intel).
- **Python 3.11** o **3.12**.
- **Java 17** o **21** (requerido por Apache Spark). Verifica con:
  ```bash
  java -version
  ```
  Si no lo tienes instalado:
  ```bash
  brew install openjdk@17
  sudo ln -sfn $(brew --prefix)/opt/openjdk@17/libexec/openjdk.jdk /Library/Java/JavaVirtualMachines/openjdk-17.jdk
  ```

---

## 🚀 Pasos de Instalación y Ejecución

### 1. Clonar el repositorio y crear el entorno virtual
En la terminal, dentro de la carpeta del proyecto:
```bash
python3 -m venv .venv
source .venv/bin/activate
pip install --upgrade pip
pip install -r requirements.txt
```

### 2. Descargar los libros de Project Gutenberg
Ejecuta el script de descarga:
```bash
python programa.py
```
Esto descargará los libros en formato `.txt` dentro de la carpeta `Books/` (con respaldo automático si el servidor principal está en mantenimiento).

### 3. Ejecutar el pipeline de procesamiento en PySpark
Abre Jupyter Notebook:
```bash
jupyter notebook
```
Abre y ejecuta todas las celdas de `Recomendador.ipynb`.
Este notebook realiza:
1. Lectura distribuida con `sc.wholeTextFiles("Books/*.txt")`.
2. Limpieza de encabezados y licencias de Gutenberg.
3. Extracción de características con **TF-IDF** (`RegexTokenizer` → `StopWordsRemover` → `CountVectorizer` → `IDF` → `Normalizer`).
4. Cálculo de **Similitud Coseno** entre todos los pares mediante `crossJoin` y un UDF vectorizado.
5. Exportación de las similitudes en `similitudes/` en formato CSV.

### 4. Iniciar la aplicación web (Streamlit)
Una vez generado el CSV en `similitudes/`, corre la aplicación interactiva:
```bash
streamlit run app.py
```
Abre en tu navegador `http://localhost:8501`. Podrás seleccionar cualquier libro del desplegable y ajustar con un slider cuántas recomendaciones deseas visualizar en tiempo real.
