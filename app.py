import glob
import os
import streamlit as st
import pandas as pd

# Configuración visual de la página
st.set_page_config(
    page_title="Recomendador de Libros By Cesar Uziel Lopez Ayon",
    page_icon="📚",
    layout="wide"
)

st.title("📚 Sistema de Recomendación de Libros (PySpark & TF-IDF) de Cesar Uziel Lopez Ayon")
st.markdown("""
Esta aplicación permite explorar las recomendaciones de libros del **Top 100 de Project Gutenberg**,
calculadas previamente mediante un pipeline de Procesamiento de Lenguaje Natural (**TF-IDF** y **Similitud Coseno**) 
ejecutado de forma distribuida en **PySpark**.
""")

# Carga de datos
@st.cache_data
def cargar_datos():
    carpeta_similitudes = "similitudes"
    if not os.path.exists(carpeta_similitudes):
        st.error(f"No se encontró la carpeta '{carpeta_similitudes}'. Asegúrate de correr el notebook `Recomendador.ipynb` primero.")
        return None
    
    archivos_csv = glob.glob(os.path.join(carpeta_similitudes, "*.csv"))
    if not archivos_csv:
        st.error(f"No hay archivos CSV dentro de '{carpeta_similitudes}'.")
        return None
    
    # Leer el CSV generado por Spark
    df = pd.read_csv(archivos_csv[0])
    # Asegurar tipos
    df['similitud'] = pd.to_numeric(df['similitud'], errors='coerce')
    return df

df_sims = cargar_datos()

if df_sims is not None and not df_sims.empty:
    libros_disponibles = sorted(df_sims['libro_a'].dropna().unique().tolist())
    
    # Sidebar con controles
    st.sidebar.header("Opciones de recomendación")
    libro_seleccionado = st.sidebar.selectbox(
        "Elige un libro:",
        libros_disponibles,
        index=0 if libros_disponibles else None
    )
    
    k = st.sidebar.slider(
        "Número de libros a recomendar (k):",
        min_value=3,
        max_value=10,
        value=5,
        step=1
    )
    
    st.subheader(f"Libro seleccionado: **{libro_seleccionado}**")
    
    # Filtrar recomendaciones para el libro seleccionado
    recs = (df_sims[df_sims['libro_a'] == libro_seleccionado]
            .sort_values(by='similitud', ascending=False)
            .head(k)
            .copy())
    
    if recs.empty:
        st.warning("No se encontraron recomendaciones para este libro.")
    else:
        # Formatear similitud a porcentaje
        recs['Porcentaje de Similitud'] = (recs['similitud'] * 100).map("{:.2f}%".format)
        recs = recs.rename(columns={'libro_b': 'Libro Recomendado', 'similitud': 'Similitud (Coseno)'})
        recs['Posición'] = range(1, len(recs) + 1)
        
        # Mostrar tabla ordenada
        st.dataframe(
            recs[['Posición', 'Libro Recomendado', 'Porcentaje de Similitud', 'Similitud (Coseno)']],
            use_container_width=True,
            hide_index=True
        )
        
        # Gráfico de barras de similitud
        st.bar_chart(
            data=recs.set_index('Libro Recomendado')['Similitud (Coseno)'],
            color="#4CAF50"
        )
else:
    st.info("Esperando que se generen los datos de similitud...")
