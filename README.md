# Proyecto PySpark: Recomendador de Libros (Top 100 de Project Gutenberg) de López Ayón Cesar Uziel Grupo 5-3 FIC

Profe, este es mi proyecto final de **Sistemas Distribuidos**: un sistema de recomendación de libros basado en contenido usando **PySpark** (TF-IDF + Similitud Coseno) con una aplicación web en **Streamlit**.

---

## ¿Qué hace cada parte de la aplicación web (`app.py`)?

La página está dividida en los **4 pasos** que nos pidió en las instrucciones:

1. **Descargar los primeros `n` libros de Gutenberg (`programa.py`):**
   - Se indica cuántos libros del Top 100 se quieren descargar (`1` a `100`) y va avanzando una barra de progreso libro por libro.
   - Usa Python y **BeautifulSoup** (sin PySpark) para bajar los `.txt` a la carpeta `Books/`.
   - También le agregué un botón de **Limpiar libros** por si se quiere vaciar `Books/`, `vectores_pesos/` y `similitudes/` para probar desde cero.

2. **Calcular vectores de pesos y matriz de similitudes (`motor_spark.py`):**
   - Corre **PySpark** en modo local (`local[*]`) sobre todos los `.txt` de `Books/`.
   - Aplica las reglas que nos dio: quitar puntuación con `string.punctuation` y quitar stopwords en inglés con `nltk`.
   - Calcula manualmente la frecuencia TF, la frecuencia documental DF, el IDF (`log(N/DF)`), los pesos TF-IDF, la norma y la similitud coseno usando operaciones DataFrame, `crossJoin` y un UDF propio; guarda todo en disco (`vectores_pesos/` y `similitudes/`).
   - No utiliza `CountVectorizer`, `IDF` ni `Normalizer` para calcular TF-IDF.

3. **Palabras más representativas de un libro:**
   - Se elige un libro de la lista desplegable y cuántas palabras se quieren ver.
   - Lee directo el archivo guardado en `vectores_pesos/` y muestra la tabla con los pesos TF-IDF y una gráfica de barras horizontal.

4. **Recomendar `n` libros similares:**
   - Se elige el libro que le gusta al usuario y cuántos libros quiere que le recomiende.
   - Lee directo la matriz guardada en `similitudes/` y muestra los libros más parecidos con su porcentaje de similitud y su gráfica.

---

## Implementación manual de TF-IDF

Para cumplir la indicación del profesor, el proyecto no utiliza una clase de una librería que calcule directamente TF-IDF. El cálculo se construye con operaciones de PySpark DataFrame:

```text
TF = frecuencia de la palabra en el documento / total de palabras del documento
DF = cantidad de documentos que contienen la palabra
IDF = log(total de documentos / DF)
TF-IDF = TF × IDF
```

Después se crea manualmente el vector de pesos de cada libro. La similitud coseno se obtiene con el producto punto de dos vectores dividido entre el producto de sus normas:

```text
coseno(A, B) = producto_punto(A, B) / (norma(A) × norma(B))
```

El archivo `motor_spark.py` realiza los conteos, agrupaciones, operaciones matemáticas y el UDF propio del producto punto. El notebook `Recomendador.ipynb` contiene el mismo procedimiento paso a paso para poder explicarlo durante la presentación.

---

## Streamlit Cloud frente a ejecución local

El archivo `packages.txt` permite que **Streamlit Cloud** instale Java 21 para la aplicación. Streamlit Cloud es útil para mostrar la interfaz y probar el flujo con pocos libros, pero el Paso 2 consume bastante CPU, memoria y almacenamiento porque procesa los textos y calcula las comparaciones entre todos los libros.

La documentación oficial de Streamlit indica que los recursos de Community Cloud están limitados y pueden cambiar; actualmente describe aproximadamente entre 0.078 y 2 núcleos de CPU, entre 690 MB y 2.7 GB de memoria y hasta 50 GB de almacenamiento. Si la aplicación alcanza esos límites, puede ralentizarse o dejar de funcionar. Consulta [los límites oficiales de Streamlit Community Cloud](https://docs.streamlit.io/deploy/streamlit-community-cloud/manage-your-app#resource-limits).

- **En Streamlit Cloud:** úsalo para mostrar la interfaz o probar con pocos libros. No es el entorno recomendado para descargar los 100 libros y calcular toda la matriz.
- **En local:** ejecuta los 4 pasos completos con Java 17 o Java 21. La memoria, CPU y almacenamiento de tu computadora estarán disponibles para procesar los 100 libros.

---

## Cómo conecté los notebooks de clase con el proyecto

* **`testConfig.ipynb` y `createRDD.ipynb`:** Configuración de `SparkSession.builder.master('local[*]')` para usar todos los hilos disponibles.
* **`DocumentSimiilarity.ipynb`:** Lectura paralela de los libros con `sc.wholeTextFiles("Books/*.txt")`.
* **`createDataframe.ipynb`:** Pasar el RDD a DataFrame con columnas `doc` y `texto`.
* **`map.ipynb`, `MoreOnRDD.ipynb` y `wordCount.ipynb`:** Limpieza de texto con expresiones regulares (`string.punctuation`) y minúsculas.
* **`Recomendador.ipynb`:** Cálculo manual de TF, DF, IDF, TF-IDF, norma y similitud coseno con operaciones de DataFrame, UDF propio y `crossJoin()`.

---

## Profe, pasos para correrlo en local (macOS, Linux o Windows)

Esta es la forma recomendada para probar los 100 libros en local. Se necesita:

- Python 3.11 o 3.12.
- Java 17 o 21 agregado al `PATH`.
- Internet para consultar Gutenberg y descargar los libros.
- Preferentemente 8 GB de RAM o más para calcular la matriz de 100 libros.

### macOS o Linux

Abre una terminal dentro de la carpeta del proyecto y ejecuta:

```bash
bash run_local_mac_linux.sh
```

El script crea `.venv`, instala `requirements.txt`, descarga las stopwords de NLTK y abre Streamlit.

También puedes abrir `run_local_mac.command` con doble clic. En macOS, la primera vez puede ser necesario darle permiso desde Terminal:

```bash
chmod +x run_local_mac.command
```

### Windows PowerShell

Abre PowerShell dentro de la carpeta del proyecto y ejecuta:

```powershell
Set-ExecutionPolicy -Scope Process Bypass
.\run_local_windows.ps1
```

El script funciona sin activar manualmente el entorno virtual y utiliza el Python de `.venv` para instalar dependencias y ejecutar la aplicación.

También puedes abrir `run_local_windows.bat` con doble clic. Ese archivo inicia PowerShell con la política necesaria y ejecuta el lanzador de Windows.

El código usa rutas compatibles con Windows y crea las salidas temporales de Spark fuera del proyecto. Si una instalación de Windows muestra un mensaje específico sobre `winutils.exe`, configura `HADOOP_HOME` apuntando a una instalación local de Hadoop que contenga `bin\winutils.exe`; es un requisito del entorno de Hadoop, no del proyecto.

En ambos sistemas, después de iniciar la aplicación abre:

**http://localhost:8501**

El Paso 1 permite solicitar de 1 a 100 libros. Después de descargar, ejecuta el Paso 2 para crear `vectores_pesos/` y `similitudes/`; finalmente utiliza los pasos 3 y 4. Las carpetas de datos se resuelven con base en la ubicación de `app.py`, así que no es necesario iniciar la terminal desde otra ruta específica.

---

## Archivos principales

- `app.py`: aplicación web de Streamlit y los cuatro pasos del proyecto.
- `programa.py`: consulta el Top 100 de Gutenberg y descarga los archivos `.txt`.
- `motor_spark.py`: procesa los libros con PySpark y calcula manualmente TF-IDF y similitud coseno.
- `requirements.txt`: dependencias de Python para Streamlit y el procesamiento.
- `packages.txt`: Java que Streamlit Cloud instala para ejecutar PySpark.
- `run_local_mac_linux.sh` y `run_local_windows.ps1`: lanzadores para ejecutar el proyecto desde una terminal.
- `run_local_mac.command` y `run_local_windows.bat`: lanzadores para iniciar el proyecto con doble clic.

La aplicación se abre directamente con Streamlit en `http://localhost:8501`.
