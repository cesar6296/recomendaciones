import shutil
from pathlib import Path

import streamlit as st
import pandas as pd

import programa


PROJECT_DIR = Path(__file__).resolve().parent
BOOKS_DIR = PROJECT_DIR / "Books"
WEIGHTS_DIR = PROJECT_DIR / "vectores_pesos"
SIMILARITIES_DIR = PROJECT_DIR / "similitudes"

st.set_page_config(
    page_title="Recomendador  de Libros de Cesar Uziel Lopez Ayon",
    page_icon="📚",
    layout="wide",
)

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


def obtener_libros_descargados(carpeta: str | Path = BOOKS_DIR) -> list[str]:
    return sorted(path.stem for path in Path(carpeta).glob("*.txt"))


def leer_palabras_representativas(
    titulo: str, n_palabras: int, carpeta_pesos: str | Path = WEIGHTS_DIR
) -> pd.DataFrame | None:
    archivos = sorted(Path(carpeta_pesos).glob("*.csv"))
    if not archivos:
        return None
    df = pd.read_csv(archivos[0])
    df_libro = df[df["doc"] == titulo].sort_values(by="peso", ascending=False)
    return df_libro.head(n_palabras).reset_index(drop=True)


def leer_recomendaciones(
    titulo: str, n_libros: int, carpeta_similitudes: str | Path = SIMILARITIES_DIR
) -> pd.DataFrame | None:
    archivos = sorted(Path(carpeta_similitudes).glob("*.csv"))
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


def contar_filas_csv(carpeta: str | Path) -> int:
    archivos = sorted(Path(carpeta).glob("*.csv"))
    if not archivos:
        return 0
    return len(pd.read_csv(archivos[0]))


def contar_libros_en_similitudes(carpeta: str | Path = SIMILARITIES_DIR) -> int:
    archivos = sorted(Path(carpeta).glob("*.csv"))
    if not archivos:
        return 0
    df = pd.read_csv(archivos[0])
    return df["libro_a"].nunique() if "libro_a" in df.columns else 0


def borrar_resultados() -> None:
    """Elimina los resultados calculados para obligar a ejecutar el paso 2."""
    for carpeta in [WEIGHTS_DIR, SIMILARITIES_DIR]:
        if carpeta.exists():
            shutil.rmtree(carpeta)
        carpeta.mkdir(parents=True, exist_ok=True)


st.markdown(
    """
    <h1 style="color: black; margin-bottom: 0;">
        Proyecto:<br>
        Recomendador de Libros de
    </h1>
    <h1 style="color: #2563EB; margin-top: 0;">
        Cesar Uziel Lopez Ayon, Jorge Alberto Soto, Luis Fernando Hernadez
    </h1>
    """,
    unsafe_allow_html=True
)

st.markdown(
    """
    <p style="color: black;">
        Sistema de recomendación basado en TF-IDF y similitud coseno
    </p>
    """,
    unsafe_allow_html=True
)

libros_disponibles = obtener_libros_descargados()
libros_procesados = contar_libros_en_similitudes()
pesos_listos = bool(list(WEIGHTS_DIR.glob("*.csv")))
similitudes_listas = bool(list(SIMILARITIES_DIR.glob("*.csv")))

m1, m2, m3 = st.columns(3)
m1.metric("Libros en disco (Books)", len(libros_disponibles))
m2.metric("Registros de pesos TF-IDF", contar_filas_csv(WEIGHTS_DIR))
m3.metric("Pares de similitud", contar_filas_csv(SIMILARITIES_DIR))

if len(libros_disponibles) > 0 and len(libros_disponibles) != libros_procesados:
    st.warning(
        f"Tienes {len(libros_disponibles)} libros en Books pero {libros_procesados} "
        "procesados en similitudes. Ejecuta el **Paso 2** para actualizar"
    )

st.divider()

col1, col2 = st.columns(2, gap="large")

# 1. Descargar los primeros "n" libros de Project Gutenberg
with col1:
    with st.container(border=True):
        st.subheader("1. Descargar libros de Gutenberg")
        st.write(
            "Descarga los primeros **N** libros en .txt"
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
                libros_antes = set(libros_disponibles)
                posiciones = list(range(1, int(n_descarga) + 1))
                barra = st.progress(0, text="Obteniendo lista del Top 100...")
                links, titles = programa.get_links(n=posiciones)
                if not links:
                    barra.empty()
                    st.error("No se pudieron obtener los enlaces de Gutenberg.")
                else:
                    BOOKS_DIR.mkdir(parents=True, exist_ok=True)
                    total = len(links)
                    correctos = 0
                    fallos = []
                    for i, (url, nombre) in enumerate(zip(links, titles), start=1):
                        barra.progress(
                            i / total,
                            text=f"Descargando {i} de {total}: {nombre}",
                        )
                        ok, detalle = programa.download_file(url, nombre, str(BOOKS_DIR))
                        if ok:
                            correctos += 1
                        else:
                            fallos.append(f"{nombre}: {detalle}")

                    libros_despues = set(obtener_libros_descargados())
                    if libros_despues != libros_antes:
                        borrar_resultados()
                        pesos_listos = False
                        similitudes_listas = False

                    if fallos:
                        st.warning(
                            f"Se procesaron {correctos} de {total} libros. "
                            f"Fallaron {len(fallos)}; puedes volver a intentar la descarga."
                        )
                    else:
                        st.success(f"¡Listo! Se procesaron {correctos} libros en Books.")
                    st.rerun()
        with b2:
            if st.button("🗑️ Limpiar libros", use_container_width=True):
                for carpeta in [BOOKS_DIR, WEIGHTS_DIR, SIMILARITIES_DIR]:
                    if carpeta.exists():
                        shutil.rmtree(carpeta)
                    carpeta.mkdir(parents=True, exist_ok=True)
                pesos_listos = False
                similitudes_listas = False
                st.warning("Carpetas Books, vectores_pesos y similitudes vaciadas.")
                st.rerun()

# 2. Calcular vectores de pesos y matriz de similitudes con PySpark
with col2:
    with st.container(border=True):
        st.subheader("2. Calcular matriz de similitudes")
        st.write(
            "Procesa los libros de la carpeta Books mediante PySpark, "
            "realiza la limpieza del texto con string.punctuation y NLTK, "
            "calcula los vectores TF-IDF y la similitud coseno entre los libros, "
            "y almacena los resultados en disco para su posterior consulta."
        )
        st.write("")
        st.write("")
        if st.button("Calcular matriz", use_container_width=True):
            try:
                import motor_spark

                barra_matriz = st.progress(0, text="Iniciando PySpark...")

                def actualizar_progreso(progreso: int, mensaje: str) -> None:
                    barra_matriz.progress(
                        max(0, min(100, int(progreso))), text=mensaje
                    )

                total_libros, total_pares = motor_spark.calcular_vectores_y_similitudes(
                    carpeta_libros=str(BOOKS_DIR),
                    carpeta_pesos=str(WEIGHTS_DIR),
                    carpeta_similitudes=str(SIMILARITIES_DIR),
                    progress_callback=actualizar_progreso,
                )
                if total_libros == 0:
                    barra_matriz.empty()
                    st.warning("No hay archivos .txt en Books. Descarga algunos primero.")
                else:
                    barra_matriz.progress(100, text="Cálculo terminado.")
                    pesos_listos = True
                    similitudes_listas = total_pares > 0
                    st.success(
                        f"¡Cálculo completado! {total_libros} libros procesados "
                        f"({total_pares} pares guardados en disco)."
                    )
            except Exception as e:
                st.error(
                    f"No se pudo ejecutar PySpark en este entorno (requiere Java 17/21 en local): {e}"
                )

col3, col4 = st.columns(2, gap="large")

# 3. Describir un libro mediante sus palabras más representativas
with col3:
    with st.container(border=True):
        st.subheader("3. Palabras más representativas")
        if not libros_disponibles:
            st.info("No hay libros descargados en Books todavía")
        elif not pesos_listos:
            st.info("Ejecuta primero el **Paso 2** para habilitar esta sección.")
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

            if st.button("Mostrar palabras representativas", use_container_width=True):
                df_palabras = leer_palabras_representativas(libro_palabras, int(n_palabras))
                if df_palabras is None:
                    st.error("No se encontró vectores_pesos. Ejecuta primero el paso 2.")
                elif df_palabras.empty:
                    st.warning("Este libro no tiene palabras en vectores_pesos/. Ejecuta el paso 2.")
                else:
                    df_palabras["Posición"] = range(1, len(df_palabras) + 1)
                    df_palabras["Peso TF-IDF"] = df_palabras["peso"].map("{:.4f}".format)
                    df_palabras = df_palabras.rename(columns={"palabra": "Palabra"})
                    st.dataframe(
                        df_palabras[["Posición", "Palabra", "Peso TF-IDF"]],
                        use_container_width=True,
                        hide_index=True,
                    )
                    st.bar_chart(
                        data=df_palabras.set_index("Palabra")["peso"],
                        horizontal=True,
                        color="#2196F3",
                    )

# 4. Recomendar "n" libros similares
with col4:
    with st.container(border=True):
        st.subheader("4. Recomendar libros similares")
        if not libros_disponibles:
            st.info("No hay libros descargados en Books todavía")
        elif not similitudes_listas:
            st.info("Ejecuta primero el **Paso 2** para habilitar esta sección.")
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

            if st.button("Recomendar libros", use_container_width=True):
                recs = leer_recomendaciones(libro_gusto, int(n_recs))
                if recs is None:
                    st.error("No se encontró similitudes. Ejecuta primero el paso 2")
                elif recs.empty:
                    st.warning("No hay recomendaciones para este libro. Ejecuta el paso 2")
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
