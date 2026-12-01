# Recomendador de Libros con PySpark (Top 100 de Project Gutenberg)

Este proyecto implementa un sistema distribuido de recomendación de libros basado en contenido (Content-Based Recommendation) utilizando el Top 100 de libros de Project Gutenberg, desarrollado con **PySpark**, **TF-IDF**, **Similitud Coseno** y una interfaz interactiva en **Streamlit**.

---

## 🖥️ Módulos de la Aplicación Web (`app.py`)

La aplicación implementa los 4 módulos solicitados:

1. **Descargar los primeros `n` libros de Gutenberg (`programa.py`):**
   - Permite ingresar cuántos libros del Top 100 descargar (`1` a `100`) y muestra una barra de progreso en tiempo real libro por libro.
   - Utiliza Python y **BeautifulSoup** (sin PySpark) para obtener los enlaces `.txt` y guardarlos en la carpeta `Books/`.
   - Incluye un botón **Limpiar libros** para vaciar `Books/`, `vectores_pesos/` y `similitudes/` si se desea iniciar una prueba desde cero.

2. **Calcular vectores de pesos y matriz de similitudes (`motor_spark.py`):**
   - Ejecuta **PySpark** en modo local (`local[*]`) sobre todos los `.txt` en `Books/`.
   - Aplica las reglas solicitadas: limpieza de puntuación usando `string.punctuation` y eliminación de stopwords en inglés usando `nltk`.
   - Calcula los vectores **TF-IDF** normalizados (norma L2) y la **similitud coseno** entre todos los pares de libros mediante `crossJoin` y un UDF.
   - Guarda ambos resultados en disco duro (`vectores_pesos/` y `similitudes/`).

3. **Describir un libro mediante sus palabras más representativas:**
   - Lista desplegable con los libros descargados y caja numérica para elegir cuántas palabras mostrar.
   - Lee directamente los vectores de pesos almacenados en `vectores_pesos/` y muestra una tabla ordenada junto con una gráfica de barras horizontal.

4. **Recomendar `n` libros similares:**
   - Lista desplegable para seleccionar un libro y caja numérica para elegir cuántas recomendaciones mostrar.
   - Lee directamente la matriz de similitudes almacenada en `similitudes/` y muestra los libros más parecidos con su porcentaje de similitud y gráfica de barras.

---

## ⚠️ Nota sobre PySpark en Streamlit Cloud vs. Ejecución Local

> **Importante:** Apache Spark corre sobre la **Máquina Virtual de Java (JVM)**. Los servidores gratuitos de **Streamlit Cloud** únicamente proveen un entorno Python y **no cuentan con Java instalado**, por lo que al presionar el botón del **Paso 2 (Calcular matriz con PySpark)** en la versión desplegada en la nube aparecerá el error `JAVA_GATEWAY_EXITED`.
>
> - **En la nube (Streamlit Cloud):** Los pasos **1, 3 y 4** funcionan directamente gracias a que los archivos `vectores_pesos/` y `similitudes/` ya fueron precalculados y incluidos en el repositorio.
> - **En local (macOS con Java 17 o 21):** Los **4 pasos completos** (incluido el cálculo distribuido en PySpark del Paso 2) funcionan al 100%.

---

## 📚 Relación con los Notebooks y Conceptos de Clase

El proyecto integra y consolida cada uno de los temas vistos a lo largo de la materia de **Sistemas Distribuidos**:

### 1. `testConfig.ipynb` y `createRDD.ipynb`
* **Lo que se vio en clase:** Configuración inicial del entorno de Spark, creación de contextos con `SparkContext('local[*]')` y comprensión de la arquitectura distribuida/hilos en local.
* **Dónde está en el proyecto:** Al inicio de `Recomendador.ipynb` y `motor_spark.py`, configurando la sesión con `SparkSession.builder.master('local[*]')`, aprovechando todos los núcleos de la máquina.

### 2. `DocumentSimiilarity.ipynb`
* **Lo que se vio en clase:** Lectura distribuida de archivos de texto completos desde disco mediante `sc.wholeTextFiles(...)`.
* **Dónde está en el proyecto:** En la carga paralela de todos los libros del Top 100 con `spark.sparkContext.wholeTextFiles("Books/*.txt")`, convirtiendo directamente los archivos leídos en un RDD de pares clave-valor `(ruta, contenido)`.

### 3. `createDataframe.ipynb`
* **Lo que se vio en clase:** Creación y transformación de DataFrames a partir de RDDs (`.toDF(...)`), esquematización con columnas nombradas, proyección con `.select()` y generación de nuevas columnas con `.withColumn()`.
* **Dónde está en el proyecto:** En la estructuración del corpus (`doc`, `texto`).

### 4. `map.ipynb`, `MoreOnRDD.ipynb` y `wordCount.ipynb`
* **Lo que se vio en clase:** Procesamiento de texto, conteo de palabras, transformación funcional con `map`/`flatMap`, limpieza mediante expresiones regulares y eliminación de signos y caracteres no alfabéticos.
* **Dónde está en el proyecto:** En la etapa de preprocesamiento y limpieza de puntuación (`string.punctuation`) y estandarización a minúsculas.

### 5. `Freq_dataframe.ipynb`
* **Lo que se vio en clase:** Concepto teórico de **TF (Term Frequency)**, normalización de vectores de texto y creación de funciones definidas por el usuario (**UDFs**) con `@F.udf(FloatType())`.
* **Dónde está en el proyecto:** En el cálculo formal de **TF-IDF normalizado (L2)** mediante `pyspark.ml`, la función UDF `@F.udf(FloatType())` para el producto punto (Similitud Coseno) y el `crossJoin()` entre todos los libros.

---

## 📋 Requisitos previos (macOS)

- **macOS** (Apple Silicon o Intel).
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

## 🚀 Pasos de Instalación y Ejecución en Local

```bash
python3 -m venv .venv
source .venv/bin/activate
pip install --upgrade pip
pip install -r requirements.txt
export JAVA_HOME=$(/usr/libexec/java_home -v 17)
streamlit run app.py
```

Abre en tu navegador `http://localhost:8501`.
