# Recomendador de Libros con PySpark (Top 100 de Project Gutenberg)

Este proyecto implementa un sistema distribuido de recomendación de libros basado en contenido (Content-Based Recommendation) utilizando el Top 100 de libros de Project Gutenberg, desarrollado con **PySpark**, **TF-IDF**, **Similitud Coseno** y una interfaz interactiva en **Streamlit**.

---

## 📋 Requisitos previos

- **macOS** (compatible con procesadores Apple Silicon M1/M2/M3/M4 e Intel).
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

### 1. Clonar / ubicar el proyecto y crear el entorno virtual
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
Esto descargará los libros en formato `.txt` dentro de la carpeta `Books/`.

### 3. Ejecutar el pipeline de procesamiento en PySpark
Abre Jupyter Notebook:
```bash
jupyter notebook
```
Abre y ejecuta todas las celdas de `Recomendador.ipynb`.
Este notebook realiza:
1. Lectura distribuida con `sc.wholeTextFiles("Books/*.txt")`.
2. Limpieza de encabezados y pies de licencia de Gutenberg.
3. Extracción de características con **TF-IDF** (`RegexTokenizer` → `StopWordsRemover` → `CountVectorizer` → `IDF` → `Normalizer`).
4. Cálculo de **Similitud Coseno** entre todos los pares mediante `crossJoin` y un UDF vectorizado.
5. Exportación de las similitudes en `similitudes/` en formato CSV.

### 4. Iniciar la aplicación web (Streamlit)
Una vez generado el CSV en `similitudes/`, corre la aplicación interactiva:
```bash
streamlit run app.py
```
Abre en tu navegador `http://localhost:8501`. Podrás seleccionar cualquier libro y ajustar con un slider cuántas recomendaciones deseas visualizar.
