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
   - Calcula los vectores **TF-IDF** normalizados y la **similitud coseno** entre todos los pares de libros usando `crossJoin` y un UDF, guardando todo en disco (`vectores_pesos/` y `similitudes/`).

3. **Palabras más representativas de un libro:**
   - Se elige un libro de la lista desplegable y cuántas palabras se quieren ver.
   - Lee directo el archivo guardado en `vectores_pesos/` y muestra la tabla con los pesos TF-IDF y una gráfica de barras horizontal.

4. **Recomendar `n` libros similares:**
   - Se elige el libro que le gusta al usuario y cuántos libros quiere que le recomiende.
   - Lee directo la matriz guardada en `similitudes/` y muestra los libros más parecidos con su porcentaje de similitud y su gráfica.

---

## ⚠️ Nota importante sobre Java 21 en Streamlit Cloud y local

Profe, agregué el archivo `packages.txt` para que **Streamlit Cloud** instale automáticamente `openjdk-21-jre`. Se utiliza Java 21 porque el entorno actual de Streamlit está basado en Debian Trixie y ya no ofrece `openjdk-17-jre-headless` como paquete instalable. Este cambio permite que PySpark encuentre Java y que el botón del **Paso 2 (Calcular matriz con PySpark)** funcione directamente en la aplicación web.

- **En Streamlit Cloud:** Los 4 pasos funcionan en línea. Solo tenga en cuenta que el servidor gratuito tiene **1 GB de RAM**, así que para probar el Paso 2 en la nube conviene hacerlo con **5 a 20 libros** (para los 100 libros completos es mejor correrlo en local).
- **En local:** Los **4 pasos completos** funcionan con Java 17 o Java 21, sin el límite de memoria de Streamlit Cloud y normalmente con mayor velocidad.

---

## Cómo conecté los notebooks de clase con el proyecto

* **`testConfig.ipynb` y `createRDD.ipynb`:** Configuración de `SparkSession.builder.master('local[*]')` para usar todos los hilos disponibles.
* **`DocumentSimiilarity.ipynb`:** Lectura paralela de los libros con `sc.wholeTextFiles("Books/*.txt")`.
* **`createDataframe.ipynb`:** Pasar el RDD a DataFrame con columnas `doc` y `texto`.
* **`map.ipynb`, `MoreOnRDD.ipynb` y `wordCount.ipynb`:** Limpieza de texto con expresiones regulares (`string.punctuation`) y minúsculas.
* **`Freq_dataframe.ipynb`:** Cálculo de **TF-IDF** normalizado con `pyspark.ml`, el UDF `@F.udf(FloatType())` para el producto punto (similitud coseno) y `crossJoin()` entre todos los libros.

---

## Profe, pasos para correrlo en local (macOS, Linux o Windows)

Esta es la forma recomendada para probar los 100 libros sin depender de Vercel ni de otro servidor. Se necesita:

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

### Windows PowerShell

Abre PowerShell dentro de la carpeta del proyecto y ejecuta:

```powershell
Set-ExecutionPolicy -Scope Process Bypass
.\run_local_windows.ps1
```

El script funciona sin activar manualmente el entorno virtual y utiliza el Python de `.venv` para instalar dependencias y ejecutar la aplicación.

En ambos sistemas, después de iniciar la aplicación abre:

**http://localhost:8501**

El Paso 1 permite solicitar de 1 a 100 libros. Después de descargar, ejecuta el Paso 2 para crear `vectores_pesos/` y `similitudes/`; finalmente utiliza los pasos 3 y 4. Las carpetas de datos se resuelven con base en la ubicación de `app.py`, así que no es necesario iniciar la terminal desde otra ruta específica.

---

## Despliegue del servidor Flask + PySpark

La carpeta `frontend/` se puede publicar en Vercel, pero el procesamiento de PySpark debe ejecutarse en un servidor con Java 17 y almacenamiento persistente. El backend ya incluye un `Dockerfile` preparado para ese propósito.

### Probar el servidor con Docker en local

Desde la carpeta del proyecto:

```bash
docker build -t recomendador-backend .
docker run --rm \
  -p 5000:5000 \
  -e FRONTEND_ORIGIN=http://localhost:5000 \
  -v recomendador-data:/data \
  recomendador-backend
```

Después se puede comprobar el servicio en:

- Página: `http://localhost:5000`
- Salud del backend: `http://localhost:5000/api/health`

El volumen `recomendador-data` conserva `Books/`, `vectores_pesos/` y `similitudes/` aunque el contenedor se reinicie.

### Variables del servidor

En el proveedor donde se despliegue el contenedor, configura:

```text
RECOMMENDER_DATA_DIR=/data
FRONTEND_ORIGIN=https://recomendacionesuziel.vercel.app
```

También se debe montar un disco persistente en `/data`. El proveedor asignará automáticamente `PORT`; el servidor ya escucha en `0.0.0.0` para aceptar conexiones externas.

### Conectar el frontend de Vercel

En `frontend/index.html`, sustituye la URL vacía por la URL pública del backend:

```javascript
window.RECOMMENDER_API_URL = "https://recomendaciones-9ppv.onrender.com";
```

El flujo recomendado es: publicar `frontend/` en Vercel y publicar este `Dockerfile` en un servicio de contenedores con Java, PySpark y disco persistente. La aplicación Streamlit (`app.py`) permanece separada y sin cambios.
