import os
import re
import time
from urllib.parse import urljoin
import requests
from bs4 import BeautifulSoup

HEADERS = {
    "User-Agent": "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36",
    "Accept-Language": "en-US,en;q=0.9",
}

URL_GUTENDEX = "https://gutendex.com/books/?sort=popular"


def _limpiar_nombre(titulo_crudo: str, fallback_id) -> str:
    """Quita '(descargas)', ' by Autor' y caracteres inválidos. Devuelve nombre con .txt."""
    nombre = titulo_crudo
    if "(" in nombre:
        nombre = nombre.split("(")[0].strip()
    nombre = nombre.split(" by ")[0].strip()

    for caracter in '<>:"/\\|?*':
        nombre = nombre.replace(caracter, "")
    nombre = re.sub(r"\s+", " ", nombre).strip()[:100]

    if not nombre:
        nombre = f"Gutenberg_Book_{fallback_id}"
    return nombre + ".txt"


def _get(url: str, timeout: int = 20, reintentos: int = 2):
    """GET con User-Agent y reintentos. Devuelve la respuesta o None."""
    for intento in range(reintentos):
        try:
            r = requests.get(url, headers=HEADERS, timeout=timeout)
            if r.status_code == 200:
                return r
        except requests.exceptions.RequestException:
            pass
        time.sleep(1.5 * (intento + 1))
    return None


def _top_desde_gutendex(cantidad: int) -> list[tuple[str, str]]:
    """Plan B: libros más populares según la API Gutendex. Devuelve [(id, titulo)]."""
    resultado = []
    url = URL_GUTENDEX
    while url and len(resultado) < cantidad:
        r = _get(url)
        if r is None:
            break
        try:
            datos = r.json()
        except ValueError:
            break
        for libro in datos.get("results", []):
            resultado.append((str(libro["id"]), libro["title"]))
        url = datos.get("next")
    return resultado


def _get_links_gutendex(posiciones) -> tuple[list[str], list[str]]:
    """Arma links y nombres usando Gutendex cuando Gutenberg no responde."""
    maximo = 100 if posiciones is None else max(posiciones)
    top = _top_desde_gutendex(maximo)

    links, titles = [], []
    vistos = set()
    for posicion, (book_id, titulo) in enumerate(top, start=1):
        if posiciones is not None and posicion not in posiciones:
            continue
        nombre = _limpiar_nombre(titulo, book_id)
        if nombre in vistos:
            nombre = nombre[:-4] + f" ({book_id}).txt"
        vistos.add(nombre)
        links.append(f"https://www.gutenberg.org/cache/epub/{book_id}/pg{book_id}.txt")
        titles.append(nombre)
    return links, titles


def get_links(n: int | list[int] = -1) -> tuple[list[str], list[str]]:
    """Obtiene los URLs y los nombres de los libros del Top 100 de Project Gutenberg.

    Orden de intentos:
      1. Gutenberg directo.
      2. Mirror de Wayback Machine.
      3. API Gutendex (libros más populares).

    Parameters
    ----------
    n : int | list[int], optional
        Un entero o lista de enteros con las posiciones deseadas (1 a 100).
        Usa -1 para obtener todos los libros.

    Returns
    -------
    links : list[str]
        Enlaces directos a los archivos TXT de los libros.
    titles : list[str]
        Nombres de archivo limpios (.txt).
    """
    if n == -1:
        posiciones = None
    elif isinstance(n, int):
        posiciones = [n]
    else:
        posiciones = list(n)

    url_base = "https://www.gutenberg.org/browse/scores/top"
    url_mirror = "http://web.archive.org/web/20261115112530/https://www.gutenberg.org/browse/scores/top"

    response = None
    url = url_base
    usando_mirror = False

    r = _get(url_base, timeout=15)
    if r is not None:
        response = r
    else:
        print("Aviso: Gutenberg no disponible. Probando mirror de archivo...")
        r = _get(url_mirror, timeout=25)
        if r is not None:
            response = r
            url = url_mirror
            usando_mirror = True

    if response is None:
        print("Aviso: ni Gutenberg ni el mirror respondieron. Usando Gutendex...")
        return _get_links_gutendex(posiciones)

    try:
        parser = BeautifulSoup(response.text, "html.parser")

        encabezado = parser.find(
            lambda tag: tag.name in ["h2", "h3"]
            and tag.get_text(strip=True)
            and "Top 100 EBooks" in tag.get_text()
        )
        if encabezado is None:
            raise ValueError("No se encontró la sección 'Top 100 EBooks' en la página.")

        lista_libros = encabezado.find_next("ol")
        if lista_libros is None:
            raise ValueError("No se encontró la lista ordenada (<ol>) de libros.")

        links = []
        titles = []

        items = lista_libros.find_all("li")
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

            match_id = re.search(r"/ebooks/(\d+)", href)
            book_id = match_id.group(1) if match_id else None

            nombre_archivo = _limpiar_nombre(titulo_crudo, book_id or posicion)

            print(f"[{posicion}/{len(items)}] {titulo_crudo}")

            if book_id:
                if usando_mirror:
                    url_txt = f"http://web.archive.org/web/2026/https://www.gutenberg.org/cache/epub/{book_id}/pg{book_id}.txt"
                else:
                    url_txt = f"https://www.gutenberg.org/cache/epub/{book_id}/pg{book_id}.txt"
            else:
                url_txt = urljoin(url, href)

            links.append(url_txt)
            titles.append(nombre_archivo)

        if not links:
            raise ValueError("La lista quedó vacía.")
        return links, titles

    except Exception as e:
        print(f"Error procesando la lista de libros: {e}. Usando Gutendex...")
        return _get_links_gutendex(posiciones)


def download_file(url: str, name: str, directory: str = "Books/"):
    """Descarga un archivo si aún no existe o está vacío.

    Si la URL principal falla, prueba otras rutas del mismo libro.
    Devuelve True si el archivo quedó en disco, False si no.
    """
    os.makedirs(directory, exist_ok=True)
    ruta_archivo = os.path.join(directory, name)

    if os.path.exists(ruta_archivo) and os.path.getsize(ruta_archivo) > 1024:
        print(f"  -> Ya existe (omitido): {name}")
        return True

    candidatas = [url]
    m = re.search(r"/epub/(\d+)/pg\d+\.txt", url)
    if m:
        book_id = m.group(1)
        candidatas += [
            f"https://www.gutenberg.org/ebooks/{book_id}.txt.utf-8",
            f"https://www.gutenberg.org/files/{book_id}/{book_id}-0.txt",
            f"https://www.gutenberg.org/files/{book_id}/{book_id}.txt",
        ]

    for candidata in candidatas:
        try:
            time.sleep(0.3)
            response = requests.get(candidata, headers=HEADERS, stream=True, timeout=30)
            response.raise_for_status()

            with open(ruta_archivo, mode="wb") as archivo:
                for fragmento in response.iter_content(chunk_size=16 * 1024):
                    if fragmento:
                        archivo.write(fragmento)

            if os.path.getsize(ruta_archivo) > 1024:
                print(f"  -> Descargado exitosamente: {name}")
                return True
        except requests.exceptions.RequestException as e:
            print(f"  -> Falló {candidata}: {e}")

    if os.path.exists(ruta_archivo) and os.path.getsize(ruta_archivo) <= 1024:
        os.remove(ruta_archivo)
    print(f"  -> No se pudo descargar: {name}")
    return False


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
