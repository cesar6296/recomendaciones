import glob
import os
import streamlit as st
import pandas as pd

import programa

# Configuración visual de la página
st.set_page_config(
    page_title="Proyecto PySpark - Recomendador de Libros",
    page_icon="📚",
    layout="wide",
)

# Forzar texto negro en toda la interfaz
st.markdown(
    """
    <style>
    .stApp, .stApp p, .stApp span, .stApp label, .stApp div,
    .stApp h1, .stApp h2, .stApp h3, .stApp h4,
    [data-testid="stMetricLabel"], [data-testid="stMetricValue"],
    [data-testid="stCaptionContainer"] {
        color: #000000 !important;
    }
    </style>
    """,
    unsafe_allow_html=True,
)

# ---------------------------------------------------------------------------
# Funciones auxiliares que leen desde disco duro (Pasos 3 y 4)
# ---------------------------------------------------------------------------
def obtener_libros_descargados(carpeta: str = "Books") -> list[str]:
    """Lista los nombres de los libros .txt disponibles en disco."""
    if not os.path.exists(carpeta):
        return []
    archivos = [
        os.path.splitext(f)[0]
        for f in os.listdir(carpeta)
        if f.endswith(".txt")
    ]
    return sorted(archivos)


def leer_palabras_representativas(
    titulo: str, n_palabras: int, carpeta_pesos: str = "vectores_pesos"
) -> pd.DataFrame | None:
    """Lee los vectores de pesos guardados en disco y extrae las top N palabras del libro."""
    archivos = glob.glob(os.path.join(carpeta_pesos, "*.csv"))
    if not archivos:
        return None
    df = pd.read_csv(archivos[0])
    df_libro = df[df["doc"] == titulo].sort_values(by="peso", ascending=False)
    return df_libro.head(n_palabras).reset_index(drop=True)


def leer_recomendaciones(
    titulo: str, n_libros: int, carpeta_similitudes: str = "similitudes"
) -> pd.DataFrame | None:
    """Lee la matriz de similitudes guardada en disco y extrae los N libros más parecidos."""
    archivos = glob.glob(os.path.join(carpeta_similitudes, "*.csv"))
    if not archivos:
        return None
    df = pd.read_csv(archivos[0])
    df["similitud"] = pd.to_numeric(df["similitud"], errors="coerce")
    recs = (
        df[df["libro_a"] == titulo]
        .sort_values(by="similitud", ascending=False)
        .head(n_libros)
        .reset_index(drop=True)
    )
    return recs


def contar_filas_csv(carpeta: str) -> int:
    """Cuenta registros de un CSV generado por Spark para mostrar métricas."""
    archivos = glob.glob(os.path.join(carpeta, "*.csv"))
    if not archivos:
        return 0
    return len(pd.read_csv(archivos[0]))


# ---------------------------------------------------------------------------
# Encabezado y métricas generales
# ---------------------------------------------------------------------------
st.title("📚 Proyecto PySpark: Recomendador de Libros")
st.caption(
    "Top 100 de Project Gutenberg · Descarga con BeautifulSoup · "
    "TF-IDF y Similitud Coseno en PySpark (`string.punctuation` + `nltk`)"
)

libros_disponibles = obtener_libros_descargados()
m1, m2, m3 = st.columns(3)
m1.metric("📖 Libros en disco (Books/)", len(libros_disponibles))
m2.metric("🔤 Registros de pesos TF-IDF", contar_filas_csv("vectores_pesos"))
m3.metric("🔗 Pares de similitud", contar_filas_csv("similitudes"))

st.divider()

# ---------------------------------------------------------------------------
# FILA 1 (Simétrica): 1. Descarga y 2. Cálculo en PySpark
# ---------------------------------------------------------------------------
col1, col2 = st.columns(2, gap="large")

with col1:
    with st.container(border=True):
        st.subheader("1. Descargar libros de Gutenberg")
        st.write(
            "Descarga los primeros **n** libros en `.txt` del Top 100 usando BeautifulSoup."
        )
        n_descarga = st.number_input(
            "Cantidad de libros a descargar:",
            min_value=1,
            max_value=100,
            value=10,
            step=1,
            key="input_descarga",
        )
        b1, b2 = st.columns(2)
        with b1:
            if st.button("📥 Descargar libros", use_container_width=True):
                with st.spinner(f"Descargando los primeros {n_descarga} libros en Books/..."):
                    posiciones = list(range(1, int(n_descarga) + 1))
                    programa.main(n=posiciones, directory="Books/")
                st.success(f"¡Listo! Se procesaron los primeros {n_descarga} libros en `Books/`.")
                st.rerun()
        with b2:
            if st.button("🗑️ Limpiar libros", use_container_width=True):
                if os.path.exists("Books"):
                    for archivo in os.listdir("Books"):
                        if archivo.endswith(".txt"):
                            os.remove(os.path.join("Books", archivo))
                st.warning("Carpeta `Books/` vaciada.")
                st.rerun()

with col2:
    with st.container(border=True):
        st.subheader("2. Calcular matriz de similitudes")
        st.write(
            "Ejecuta PySpark sobre `Books/` (`string.punctuation` + `nltk`) "
            "y guarda `vectores_pesos/` y `similitudes/` en disco."
        )
        st.write("")  # Espaciador para alinear altura con la tarjeta izquierda
        st.write("")
        if st.button("⚙️ Calcular matriz con PySpark", use_container_width=True):
            try:
                import motor_spark

                with st.spinner("Ejecutando pipeline TF-IDF y similitud coseno en PySpark..."):
                    total_libros, total_pares = motor_spark.calcular_vectores_y_similitudes()
                if total_libros == 0:
                    st.warning("No hay archivos `.txt` en `Books/`. Descarga algunos primero.")
                else:
                    st.success(
                        f"¡Cálculo completado! {total_libros} libros procesados "
                        f"({total_pares} pares guardados en disco)."
                    )
            except Exception as e:
                st.error(
                    f"No se pudo ejecutar PySpark en este entorno (requiere Java 17/21 en local): {e}"
                )

# ---------------------------------------------------------------------------
# FILA 2 (Simétrica): 3. Palabras representativas y 4. Recomendaciones
# ---------------------------------------------------------------------------
col3, col4 = st.columns(2, gap="large")

with col3:
    with st.container(border=True):
        st.subheader("3. Palabras más representativas")
        if not libros_disponibles:
            st.info("No hay libros descargados en `Books/` todavía.")
        else:
            c3_a, c3_b = st.columns([3, 1])
            with c3_a:
                libro_palabras = st.selectbox(
                    "Elige un libro:",
                    libros_disponibles,
                    key="select_palabras",
                )
            with c3_b:
                n_palabras = st.number_input(
                    "Palabras:",
                    min_value=1,
                    max_value=50,
                    value=10,
                    step=1,
                    key="input_palabras",
                )

            if st.button("🔍 Mostrar palabras representativas", use_container_width=True):
                df_palabras = leer_palabras_representativas(libro_palabras, int(n_palabras))
                if df_palabras is None:
                    st.error("No se encontró `vectores_pesos/`. Ejecuta primero el paso 2.")
                elif df_palabras.empty:
                    st.warning("Este libro no tiene palabras en `vectores_pesos/`. Ejecuta el paso 2.")
                else:
                    df_palabras["Posición"] = range(1, len(df_palabras) + 1)
                    df_palabras["Peso TF-IDF"] = df_palabras["peso"].map("{:.4f}".format)
                    df_palabras = df_palabras.rename(columns={"palabra": "Palabra"})
                    st.dataframe(
                        df_palabras[["Posición", "Palabra", "Peso TF-IDF"]],
                        use_container_width=True,
                        hide_index=True,
                    )

with col4:
    with st.container(border=True):
        st.subheader("4. Recomendar libros similares")
        if not libros_disponibles:
            st.info("No hay libros descargados en `Books/` todavía.")
        else:
            c4_a, c4_b = st.columns([3, 1])
            with c4_a:
                libro_gusto = st.selectbox(
                    "Elige el libro que te gusta:",
                    libros_disponibles,
                    key="select_recomendar",
                )
            with c4_b:
                n_recs = st.number_input(
                    "Libros:",
                    min_value=1,
                    max_value=20,
                    value=5,
                    step=1,
                    key="input_recs",
                )

            if st.button("✨ Recomendar libros", use_container_width=True):
                recs = leer_recomendaciones(libro_gusto, int(n_recs))
                if recs is None:
                    st.error("No se encontró `similitudes/`. Ejecuta primero el paso 2.")
                elif recs.empty:
                    st.warning("No hay recomendaciones para este libro. Ejecuta el paso 2.")
                else:
                    recs["Posición"] = range(1, len(recs) + 1)
                    recs["Similitud"] = (recs["similitud"] * 100).map("{:.2f}%".format)
                    recs = recs.rename(
                        columns={"libro_b": "Libro Recomendado", "similitud": "Coseno"}
                    )
                    st.dataframe(
                        recs[["Posición", "Libro Recomendado", "Similitud", "Coseno"]],
                        use_container_width=True,
                        hide_index=True,
                    )
                    st.bar_chart(
                        data=recs.set_index("Libro Recomendado")["Coseno"],
                        color="#4CAF50",
                    )
