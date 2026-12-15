# Proyecto PySpark: Recomendador de Libros (Top 100 de Project Gutenberg) de López Ayón Cesar Uziel Grupo 5-3 FIC

Profe, este es mi proyecto final de **Sistemas Distribuidos**: un sistema de recomendación de libros basado en contenido usando **PySpark** (TF-IDF + Similitud Coseno) con una aplicación web en **Streamlit**.

---

## Explicación de mi aplicación (app.py)

Profe, dividí mi aplicación en los **4 pasos** que nos pidió en las instrucciones:

1. **Descargar los primeros `n` libros de Gutenberg (`programa.py`):**
   - Creo una caja para que el usuario indique cuántos libros del Top 100 quiere descargar, desde `1` hasta `100`.
   - Uso Python, requests y **BeautifulSoup** —sin PySpark en este paso— para obtener los enlaces y guardar los archivos `.txt` en `Books/`.
   - Agregué una barra de progreso, reintentos para descargas temporales y un botón para limpiar `Books/`, `vectores_pesos/` y `similitudes/`.

2. **Calcular los vectores de pesos y la matriz de similitudes (`motor_spark.py`):**
   - Ejecuto **PySpark** en modo local (`local[*]`) sobre todos los `.txt` de `Books/`.
   - Aplico las reglas que nos dio: elimino la puntuación usando `string.punctuation` y elimino las stopwords en inglés obtenidas con `nltk`.
   - Calculo manualmente TF, DF, IDF (`log(N/DF)`), TF-IDF, la norma y la similitud coseno usando operaciones DataFrame. Para el producto punto uno los pesos por palabra compartida y genero las parejas de libros con `crossJoin`.
   - No utilizo `CountVectorizer`, `IDF` ni `Normalizer` para calcular TF-IDF. Guardo los pesos en `vectores_pesos/` y la matriz en `similitudes/`.

3. **Palabras más representativas de un libro:**
   - Permito que el usuario seleccione un libro y escriba cuántas palabras quiere consultar.
   - Leo los pesos guardados en `vectores_pesos/`, los ordeno y muestro las palabras con mayor peso en una tabla y una gráfica.

4. **Recomendar `n` libros similares:**
   - Permito que el usuario seleccione el libro que le gusta y la cantidad de recomendaciones.
   - Leo la matriz guardada en `similitudes/`, ordeno los resultados por similitud y muestro los libros recomendados.

---

## Cómo implementé manualmente TF-IDF

Profe, para cumplir la indicación de no usar una librería que calcule directamente TF-IDF, yo construí el cálculo con operaciones de PySpark DataFrame. Primero cuento las palabras de cada libro; después calculo TF, DF e IDF, y finalmente multiplico TF por IDF:

```text
TF = frecuencia de la palabra en el documento / total de palabras del documento
DF = cantidad de documentos que contienen la palabra
IDF = log(total de documentos / DF)
TF-IDF = TF × IDF
```

Después construyo manualmente el vector de pesos de cada libro. Para comparar dos libros, calculo la norma de cada vector y obtengo la similitud coseno con el producto punto:

```text
coseno(A, B) = producto_punto(A, B) / (norma(A) × norma(B))
```

En `motor_spark.py` hago los conteos, las agrupaciones y las operaciones matemáticas. Para calcular el producto punto, uno los pesos normalizados de dos copias de la tabla por la columna `palabra`, multiplico los pesos compartidos y sumo por pareja de libros. En `Recomendador.ipynb` dejé el mismo procedimiento paso a paso para poder explicarlo durante la presentación.

---

## Por qué ejecuto la matriz grande en local

Profe, agregué `packages.txt` para que **Streamlit Cloud** pueda instalar Java 21. La aplicación funciona en Streamlit, pero el Paso 2 consume bastante CPU, memoria y almacenamiento: primero procesa los textos, calcula los pesos y después compara todos los libros entre sí.

Por eso, en Streamlit Cloud uso la aplicación principalmente para mostrar la interfaz o hacer pruebas con pocos libros. Community Cloud tiene límites de CPU, memoria y almacenamiento que pueden cambiar; si la aplicación los alcanza, puede ralentizarse o dejar de funcionar. La referencia está en [los límites oficiales de Streamlit Community Cloud](https://docs.streamlit.io/deploy/streamlit-community-cloud/manage-your-app#resource-limits).

En local sí puedo ejecutar los 4 pasos completos con Java 17 o Java 21, porque el cálculo utiliza los recursos de mi computadora. Por eso, para descargar los 100 libros y calcular toda la matriz de similitudes, la demostración principal la realizaré en local.

---

## Cómo relacioné lo visto en clase con mi proyecto

* En `testConfig.ipynb` y `createRDD.ipynb` vi la configuración de `SparkSession` con `local[*]`, que uso para aprovechar los hilos disponibles.
* De `DocumentSimiilarity.ipynb` tomé la lectura paralela con `wholeTextFiles("Books/*.txt")`.
* De `createDataframe.ipynb` tomé la conversión del RDD a un DataFrame con las columnas `doc` y `texto`.
* De `map.ipynb`, `MoreOnRDD.ipynb` y `wordCount.ipynb` retomé la limpieza de texto y el conteo de palabras.
* En `Recomendador.ipynb` documenté mi implementación manual de TF, DF, IDF, TF-IDF, norma y similitud coseno.

---

## Cómo puede correrlo en local

Profe, para ejecutar mi proyecto en una computadora local se necesita:

- Python 3.11 o 3.12.
- Java 17 o 21 agregado al `PATH`.
- Internet para consultar Gutenberg y descargar los libros.
- Preferentemente 8 GB de RAM o más para calcular la matriz de 100 libros.

### Si se ejecuta en macOS o Linux

Abro una terminal dentro de la carpeta del proyecto y ejecuto:

```bash
bash run_local_mac_linux.sh
```

El script crea el entorno virtual `.venv`, instala `requirements.txt`, descarga las stopwords de NLTK y abre Streamlit.

### Si se ejecuta en Windows PowerShell

Abro PowerShell dentro de la carpeta del proyecto y ejecuto:

```powershell
Set-ExecutionPolicy -Scope Process Bypass
.\run_local_windows.ps1
```

El script funciona sin activar manualmente el entorno virtual; utiliza el Python de `.venv` para instalar las dependencias y ejecutar la aplicación.

El código usa rutas compatibles con Windows y crea las salidas temporales de Spark fuera del proyecto. Si una instalación de Windows muestra un mensaje específico sobre `winutils.exe`, configura `HADOOP_HOME` apuntando a una instalación local de Hadoop que contenga `bin\winutils.exe`; es un requisito del entorno de Hadoop, no del proyecto.

En ambos sistemas, después de iniciar la aplicación abro:

**http://localhost:8501**

Con el Paso 1 puedo solicitar de 1 a 100 libros. Después de descargarlos, ejecuto el Paso 2 para crear `vectores_pesos/` y `similitudes/`; finalmente utilizo los pasos 3 y 4. Las carpetas de datos se resuelven con base en la ubicación de `app.py`, así que no necesito iniciar la terminal desde otra ruta específica.

---

## Archivos que entrego

- En `app.py` implementé la aplicación web de Streamlit y los cuatro pasos del proyecto.
- En `programa.py` implementé la consulta al Top 100 de Gutenberg y la descarga de los archivos `.txt`.
- En `motor_spark.py` implementé manualmente TF-IDF y la similitud coseno con PySpark.
- En `requirements.txt` dejé las dependencias de Python.
- En `packages.txt` indiqué el Java que Streamlit Cloud instala para PySpark.
- En `run_local_mac_linux.sh` y `run_local_windows.ps1` dejé los lanzadores para ejecutar el proyecto desde una terminal.

La aplicación se abre directamente con Streamlit en `http://localhost:8501`.
