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

st.title("📚 Proyecto PySpark: Recomendador de Libros (Project Gutenberg)")
st.markdown(
    """
Aplicación web interactiva que implementa los 4 módulos solicitados:
1. **Descarga** de los primeros *n* libros del Top 100 de Project Gutenberg (BeautifulSoup).
2. **Cálculo distribuido** de vectores de pesos TF-IDF y matriz de similitudes (PySpark + `string.punctuation` + `nltk`).
3. **Palabras más representativas** de un libro leyendo los vectores de pesos en disco.
4. **Recomendación de libros** leyendo la matriz de similitudes en disco.
"""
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


# ---------------------------------------------------------------------------
# SECCIÓN 1 Y 2: Descarga y Cálculo en PySpark
# ---------------------------------------------------------------------------
col1, col2 = st.columns(2)

with col1:
    st.header("1. Descargar libros de Gutenberg")
    n_descarga = st.number_input(
        "¿Cuántos libros del Top 100 deseas descargar?",
        min_value=1,
        max_value=100,
        value=10,
        step=1,
        key="input_descarga",
    )
    if st.button("📥 Descargar libros", use_container_width=True):
        with st.spinner(f"Descargando los primeros {n_descarga} libros en Books/..."):
            posiciones = list(range(1, int(n_descarga) + 1))
            programa.main(n=posiciones, directory="Books/")
        st.success(f"¡Listo! Se procesaron los primeros {n_descarga} libros en `Books/`.")

with col2:
    st.header("2. Calcular matriz de similitudes")
    st.caption(
        "Ejecuta PySpark sobre `Books/` usando `string.punctuation` y stopwords de `nltk`, "
        "y guarda `vectores_pesos/` y `similitudes/` en disco duro."
    )
    if st.button("⚙️ Calcular matriz con PySpark", use_container_width=True):
        try:
            import motor_spark

            with st.spinner("Ejecutando pipeline TF-IDF y similitud coseno en PySpark..."):
                total_libros, total_pares = motor_spark.calcular_vectores_y_similitudes()
            if total_libros == 0:
                st.warning("No hay archivos `.txt` en la carpeta `Books/`. Descarga algunos primero.")
            else:
                st.success(
                    f"¡Cálculo completado! {total_libros} libros procesados "
                    f"({total_pares} pares guardados en disco)."
                )
        except Exception as e:
            st.error(
                f"No se pudo ejecutar PySpark en este entorno (recuerda que Spark requiere Java 17/21 en local): {e}"
            )

st.divider()

libros_disponibles = obtener_libros_descargados()

# ---------------------------------------------------------------------------
# SECCIÓN 3: Palabras más representativas de un libro
# ---------------------------------------------------------------------------
st.header("3. Palabras más representativas de un libro")

if not libros_disponibles:
    st.info("No hay libros descargados en `Books/` todavía.")
else:
    c3_1, c3_2 = st.columns([3, 1])
    with c3_1:
        libro_palabras = st.selectbox(
            "Elige un libro descargado:",
            libros_disponibles,
            key="select_palabras",
        )
    with c3_2:
        n_palabras = st.number_input(
            "Cantidad de palabras:",
            min_value=1,
            max_value=50,
            value=10,
            step=1,
            key="input_palabras",
        )

    if st.button("🔍 Mostrar palabras representativas"):
        df_palabras = leer_palabras_representativas(libro_palabras, int(n_palabras))
        if df_palabras is None:
            st.error("No se encontró `vectores_pesos/`. Ejecuta primero el paso 2.")
        elif df_palabras.empty:
            st.warning(
                "Este libro no tiene palabras registradas en `vectores_pesos/`. "
                "Vuelve a ejecutar el paso 2 para incluirlo."
            )
        else:
            df_palabras["Posición"] = range(1, len(df_palabras) + 1)
            df_palabras["Peso TF-IDF"] = df_palabras["peso"].map("{:.4f}".format)
            df_palabras = df_palabras.rename(columns={"palabra": "Palabra"})
            st.dataframe(
                df_palabras[["Posición", "Palabra", "Peso TF-IDF"]],
                use_container_width=True,
                hide_index=True,
            )

st.divider()

# ---------------------------------------------------------------------------
# SECCIÓN 4: Recomendar "n" libros similares
# ---------------------------------------------------------------------------
st.header("4. Recomendar libros similares")

if not libros_disponibles:
    st.info("No hay libros descargados en `Books/` todavía.")
else:
    c4_1, c4_2 = st.columns([3, 1])
    with c4_1:
        libro_gusto = st.selectbox(
            "Elige el libro que te gusta:",
            libros_disponibles,
            key="select_recomendar",
        )
    with c4_2:
        n_recs = st.number_input(
            "Cantidad de libros a recomendar:",
            min_value=1,
            max_value=20,
            value=5,
            step=1,
            key="input_recs",
        )

    if st.button("✨ Recomendar libros"):
        recs = leer_recomendaciones(libro_gusto, int(n_recs))
        if recs is None:
            st.error("No se encontró `similitudes/`. Ejecuta primero el paso 2.")
        elif recs.empty:
            st.warning(
                "No se encontraron recomendaciones para este libro. "
                "Vuelve a ejecutar el paso 2 para actualizar la matriz."
            )
        else:
            recs["Posición"] = range(1, len(recs) + 1)
            recs["Porcentaje de Similitud"] = (recs["similitud"] * 100).map("{:.2f}%".format)
            recs = recs.rename(
                columns={"libro_b": "Libro Recomendado", "similitud": "Similitud (Coseno)"}
            )
            st.dataframe(
                recs[["Posición", "Libro Recomendado", "Porcentaje de Similitud", "Similitud (Coseno)"]],
                use_container_width=True,
                hide_index=True,
            )
            st.bar_chart(
                data=recs.set_index("Libro Recomendado")["Similitud (Coseno)"],
                color="#4CAF50",
            )
