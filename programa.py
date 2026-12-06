import os
import re
import time
from urllib.parse import urljoin
import requests
from bs4 import BeautifulSoup


def _items_top100(html: str):
    """Devuelve los <li> del primer Top 100 EBooks que sí tenga libros.

    Orden de búsqueda: yesterday -> 7 days -> 30 days. Gutenberg a veces deja
    vacías las listas de ayer y 7 días, así que se usa la primera que tenga libros.
    Solo acepta listas cuyos enlaces sean de libros (/ebooks/<id>), para no
    confundirse con la lista de autores.
    """
    parser = BeautifulSoup(html, "html.parser")
    encabezados = parser.find_all(
        lambda tag: tag.name in ["h2", "h3"]
        and tag.get_text(strip=True)
        and "Top 100 EBooks" in tag.get_text()
    )
    for encabezado in encabezados:
        lista = encabezado.find_next("ol")
        if lista is None:
            continue
        items = lista.find_all("li")
        if not items:
            continue
        primer_enlace = items[0].find("a")
        if primer_enlace is None or not re.search(
            r"/ebooks/\d+", primer_enlace.get("href", "")
        ):
            continue
        titulo_lista = lista.find_previous(["h2", "h3"])
        nombre_lista = titulo_lista.get_text(strip=True) if titulo_lista else "?"
        print(f"Usando lista: {nombre_lista} ({len(items)} libros)")
        return items
    return []


def get_links(n: int | list[int] = -1) -> tuple[list[str], list[str]]:
    """Obtiene los URLs y los nombres de los libros del Top 100 de Project Gutenberg.

    Soporta fallback automático a mirror de archivo (Wayback Machine) si Gutenberg
    está en mantenimiento temporal (503 Service Unavailable) o si su página no
    trae libros en el Top 100.

    Parameters
    ----------
    n : int | list[int], optional
        Un entero o lista de enteros con las posiciones de los libros deseados (1 a 100).
        Usa -1 para obtener todos los libros.

    Returns
    -------
    links : list[str]
        Enlaces directos a los archivos TXT de los libros.
    titles : list[str]
        Nombres de archivo limpios (.txt).
    """
    url_base = "https://www.gutenberg.org/browse/scores/top"
    url_mirror = "http://web.archive.org/web/20261115112530/https://www.gutenberg.org/browse/scores/top"
    headers = {
        "User-Agent": "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36"
    }

    url = url_base
    usando_mirror = False

    try:
        response = requests.get(url, headers=headers, timeout=15)
        response.raise_for_status()
    except (requests.exceptions.RequestException, requests.exceptions.HTTPError) as e:
        print(f"Aviso: Servidor principal de Gutenberg no disponible ({e}). Usando mirror de archivo histórico...")
        url = url_mirror
        usando_mirror = True
        try:
            response = requests.get(url, headers=headers, timeout=25)
            response.raise_for_status()
        except requests.exceptions.RequestException as err_mirror:
            print(f"Error de conexión con el mirror: {err_mirror}")
            return [], []

    try:
        items = _items_top100(response.text)

        # Si Gutenberg respondió pero sin libros en el Top 100, probar el mirror
        if not items and not usando_mirror:
            print("Aviso: la página de Gutenberg no trae libros en el Top 100. Usando mirror de archivo histórico...")
            url = url_mirror
            usando_mirror = True
            response = requests.get(url, headers=headers, timeout=25)
            response.raise_for_status()
            items = _items_top100(response.text)

        if not items:
            raise ValueError("No se encontró ninguna lista del Top 100 EBooks con libros.")

        if n == -1:
            posiciones = None
        elif isinstance(n, int):
            posiciones = [n]
        else:
            posiciones = list(n)

        links = []
        titles = []

        for posicion, elemento in enumerate(items, start=1):
            if posiciones is not None and posicion not in posiciones:
                continue

            enlace = elemento.find("a")
            if enlace is None:
                continue

            titulo_crudo = enlace.get_text(strip=True)
            href = enlace.get("href")
            if not href:
                continue

            # Extraer ID del libro (ej. /ebooks/84)
            match_id = re.search(r"/ebooks/(\d+)", href)
            book_id = match_id.group(1) if match_id else None

            # Limpiar nombre de archivo: quitar "(12345 descargas)" y caracteres inválidos
            nombre_archivo = titulo_crudo
            if "(" in nombre_archivo:
                nombre_archivo = nombre_archivo.split("(")[0].strip()

            caracteres_invalidos = '<>:"/\\|?*'
            for caracter in caracteres_invalidos:
                nombre_archivo = nombre_archivo.replace(caracter, "")
            nombre_archivo = re.sub(r"\s+", " ", nombre_archivo).strip()

            if not nombre_archivo:
                nombre_archivo = f"Gutenberg_Book_{book_id or posicion}"
            nombre_archivo += ".txt"

            print(f"[{posicion}/{len(items)}] {titulo_crudo}")

            # Construir URL directa de descarga
            if book_id:
                if usando_mirror:
                    url_txt = f"http://web.archive.org/web/2026/https://www.gutenberg.org/cache/epub/{book_id}/pg{book_id}.txt"
                else:
                    url_txt = f"https://www.gutenberg.org/cache/epub/{book_id}/pg{book_id}.txt"
            else:
                url_libro = urljoin(url, href)
                url_txt = url_libro

            links.append(url_txt)
            titles.append(nombre_archivo)

        return links, titles

    except Exception as e:
        print(f"Error procesando la lista de libros: {e}")
        return [], []


def download_file(url: str, name: str, directory: str = "Books/"):
    """Descarga un archivo si aún no existe o está vacío."""
    ruta_archivo = os.path.join(directory, name)

    # Si ya existe y pesa más de 1KB, omitir descarga
    if os.path.exists(ruta_archivo) and os.path.getsize(ruta_archivo) > 1024:
        print(f"  -> Ya existe (omitido): {name}")
        return

    headers = {
        "User-Agent": "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36"
    }

    try:
        time.sleep(0.3)
        response = requests.get(url, headers=headers, stream=True, timeout=30)
        response.raise_for_status()

        with open(ruta_archivo, mode="wb") as archivo:
            for fragmento in response.iter_content(chunk_size=16 * 1024):
                if fragmento:
                    archivo.write(fragmento)

        print(f"  -> Descargado exitosamente: {name}")

    except requests.exceptions.RequestException as e:
        print(f"  -> Error al descargar {name}: {e}")
        if os.path.exists(ruta_archivo) and os.path.getsize(ruta_archivo) == 0:
            os.remove(ruta_archivo)


def store_files(links: list[str], names: list[str], directory: str = "Books/"):
    """Descarga secuencialmente la lista de libros."""
    os.makedirs(directory, exist_ok=True)
    for url, name in zip(links, names):
        download_file(url, name, directory)


def main(n: int | list[int] = -1, directory: str = "Books/"):
    """Función principal."""
    print("Iniciando obtención del Top 100 de Project Gutenberg...")
    links, titles = get_links(n)
    print(f"\nSe encontraron {len(links)} libros para procesar/descargar.\n")
    store_files(links, titles, directory)
    print("\n¡Descarga y verificación completada!")


if __name__ == "__main__":
    main(n=-1, directory="Books/")
