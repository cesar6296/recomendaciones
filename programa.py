import os
import re
import time
from pathlib import Path

import requests
from bs4 import BeautifulSoup


GUTENBERG_TOP_URL = "https://www.gutenberg.org/browse/scores/top"
USER_AGENT = (
    "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) "
    "AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36"
)
NOMBRES_RESERVADOS_WINDOWS = {
    "CON",
    "PRN",
    "AUX",
    "NUL",
    *{f"COM{i}" for i in range(1, 10)},
    *{f"LPT{i}" for i in range(1, 10)},
}


def get_links(n: int | list[int] = -1) -> tuple[list[str], list[str]]:
    """Obtiene enlaces TXT y nombres del Top 100 actual de Project Gutenberg."""
    if n == -1:
        posiciones = None
    elif isinstance(n, int):
        if n < 1:
            raise ValueError("La cantidad solicitada debe ser mayor que cero.")
        posiciones = list(range(1, n + 1))
    else:
        posiciones = list(n)

    if posiciones is not None and any(posicion < 1 or posicion > 100 for posicion in posiciones):
        raise ValueError("Las posiciones solicitadas deben estar entre 1 y 100.")

    try:
        response = requests.get(
            GUTENBERG_TOP_URL,
            headers={"User-Agent": USER_AGENT},
            timeout=20,
        )
        response.raise_for_status()
    except requests.exceptions.RequestException as exc:
        print(f"Error al consultar el Top 100 de Gutenberg: {exc}")
        return [], []

    try:
        parser = BeautifulSoup(response.text, "html.parser")
        encabezado = parser.find(
            lambda tag: tag.name in ["h2", "h3"]
            and "Top 100 EBooks" in tag.get_text(" ", strip=True)
        )
        if encabezado is None:
            raise ValueError("No se encontró la sección 'Top 100 EBooks'.")

        lista_libros = encabezado.find_next("ol")
        if lista_libros is None:
            raise ValueError("No se encontró la lista de libros del Top 100.")

        items = lista_libros.find_all("li")
        cantidad_requerida = 100 if posiciones is None else max(posiciones, default=0)
        if len(items) < cantidad_requerida:
            raise ValueError(
                f"La página no contiene las posiciones solicitadas; solo se encontraron {len(items)} libros."
            )

        links: list[str] = []
        titles: list[str] = []
        for posicion, elemento in enumerate(items[:100], start=1):
            if posiciones is not None and posicion not in posiciones:
                continue

            enlace = elemento.find("a", href=True)
            if enlace is None:
                continue

            titulo_crudo = enlace.get_text(strip=True)
            match_id = re.search(r"/ebooks/(\d+)", enlace["href"])
            if match_id is None:
                print(f"Aviso: se omitió un libro sin ID de Gutenberg: {titulo_crudo}")
                continue

            book_id = match_id.group(1)
            nombre_archivo = titulo_crudo.split("(", 1)[0].strip()
            nombre_archivo = re.sub(r'[<>:"/\\|?*]', "", nombre_archivo)
            nombre_archivo = re.sub(r"\s+", " ", nombre_archivo).strip(" .")
            nombre_windows = nombre_archivo.split(".", 1)[0].upper()
            if nombre_windows in NOMBRES_RESERVADOS_WINDOWS:
                nombre_archivo = f"Gutenberg_Book_{book_id}"
            nombre_archivo = nombre_archivo or f"Gutenberg_Book_{book_id}"

            links.append(
                f"https://www.gutenberg.org/cache/epub/{book_id}/pg{book_id}.txt"
            )
            titles.append(f"{nombre_archivo}.txt")

        return links, titles
    except (AttributeError, ValueError, TypeError) as exc:
        print(f"Error procesando la lista de Gutenberg: {exc}")
        return [], []


def _es_txt_valido(ruta: Path) -> bool:
    """Comprueba que exista un archivo no vacío y que no sea una página HTML."""
    try:
        if ruta.stat().st_size <= 1024:
            return False
        with ruta.open("rb") as archivo:
            inicio = archivo.read(4096).lstrip().lower()
    except OSError:
        return False

    if not inicio or b"\x00" in inicio:
        return False
    return not (
        inicio.startswith(b"<!doctype html")
        or inicio.startswith(b"<html")
        or b"<html" in inicio[:1024]
    )


def download_file(
    url: str, name: str, directory: str = "Books/"
) -> tuple[bool, str]:
    """Descarga un TXT de forma atómica y devuelve estado y detalle."""
    carpeta = Path(directory)
    carpeta.mkdir(parents=True, exist_ok=True)
    ruta_archivo = carpeta / name
    ruta_temporal = ruta_archivo.with_name(f".{ruta_archivo.name}.part")

    if _es_txt_valido(ruta_archivo):
        mensaje = "ya existía y se conservó"
        print(f"  -> {mensaje.capitalize()}: {name}")
        return True, mensaje

    ultimo_error: Exception | None = None
    for intento in range(1, 4):
        response = None
        try:
            if intento > 1:
                time.sleep(0.5 * intento)
            else:
                time.sleep(0.3)

            response = requests.get(
                url,
                headers={"User-Agent": USER_AGENT},
                stream=True,
                timeout=(15, 60),
            )
            response.raise_for_status()

            content_type = response.headers.get("Content-Type", "").lower()
            if "html" in content_type:
                raise ValueError(f"la respuesta fue HTML ({content_type})")

            with ruta_temporal.open("wb") as archivo:
                for fragmento in response.iter_content(chunk_size=16 * 1024):
                    if fragmento:
                        archivo.write(fragmento)

            if not _es_txt_valido(ruta_temporal):
                raise ValueError("el archivo descargado está vacío, incompleto o no es TXT")

            os.replace(ruta_temporal, ruta_archivo)
            print(f"  -> Descargado correctamente: {name}")
            return True, "descargado correctamente"
        except (OSError, ValueError, requests.exceptions.RequestException) as exc:
            ultimo_error = exc
            if ruta_temporal.exists():
                ruta_temporal.unlink()
            if intento < 3:
                print(f"  -> Reintento {intento}/2 para {name}: {exc}")
        finally:
            if response is not None:
                response.close()

    detalle = str(ultimo_error or "error desconocido")
    print(f"  -> Error al descargar {name}: {detalle}")
    return False, detalle


def store_files(links: list[str], names: list[str], directory: str = "Books/"):
    """Descarga secuencialmente la lista y devuelve éxitos y fallos."""
    correctos = 0
    fallos = []
    for url, name in zip(links, names):
        ok, detalle = download_file(url, name, directory)
        if ok:
            correctos += 1
        else:
            fallos.append((name, detalle))
    return correctos, fallos


def main(n: int | list[int] = -1, directory: str = "Books/"):
    """Función principal."""
    print("Iniciando obtención del Top 100 de Project Gutenberg...")
    links, titles = get_links(n)
    correctos, fallos = store_files(links, titles, directory)
    print(f"\nLibros disponibles correctamente: {correctos} de {len(links)}.")
    if fallos:
        print("Fallos:")
        for name, detalle in fallos:
            print(f"- {name}: {detalle}")


if __name__ == "__main__":
    main(n=-1, directory="Books/")
