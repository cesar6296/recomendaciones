import os
import shutil
import threading
import uuid
from pathlib import Path

import pandas as pd
from flask import Flask, Response, jsonify, request, send_file, send_from_directory

import programa


ROOT = Path(__file__).resolve().parent
FRONTEND_DIR = ROOT / "frontend"
DATA_DIR = Path(os.environ.get("RECOMMENDER_DATA_DIR", str(ROOT))).resolve()
BOOKS_DIR = DATA_DIR / "Books"
WEIGHTS_DIR = DATA_DIR / "vectores_pesos"
SIMILARITIES_DIR = DATA_DIR / "similitudes"

app = Flask(__name__, static_folder=str(FRONTEND_DIR), static_url_path="")

_JOB_LOCK = threading.Lock()
_JOB = {
    "id": None,
    "state": "idle",
    "progress": 0,
    "message": "Aún no se ha ejecutado el procesamiento.",
    "total_libros": 0,
    "total_pares": 0,
    "error": None,
}

_DOWNLOAD_LOCK = threading.Lock()
_DOWNLOAD_JOB = {
    "id": None,
    "state": "idle",
    "progress": 0,
    "message": "Aún no se ha iniciado una descarga.",
    "requested": 0,
    "found_links": 0,
    "downloaded": 0,
    "current_book": "",
    "failures": [],
    "error": None,
}


def _configure_java() -> None:
    """Configura JAVA_HOME cuando el sistema lo puede localizar automáticamente."""
    if os.environ.get("JAVA_HOME"):
        return

    java_home_command = Path("/usr/libexec/java_home")
    if java_home_command.exists():
        import subprocess

        result = subprocess.run(
            [str(java_home_command), "-v", "17"],
            capture_output=True,
            text=True,
            check=False,
        )
        if result.returncode == 0 and result.stdout.strip():
            os.environ["JAVA_HOME"] = result.stdout.strip()


def _csv_file(directory: Path) -> Path | None:
    files = sorted(directory.glob("*.csv")) if directory.exists() else []
    return files[0] if files else None


def _download_csv(directory: Path, filename: str):
    csv_path = _csv_file(directory)
    if csv_path is None:
        return jsonify({"error": "Todavía no existe este resultado. Ejecuta primero el Paso 2."}), 404
    return send_file(csv_path, mimetype="text/csv", as_attachment=True, download_name=filename)


def _book_names() -> list[str]:
    return sorted(path.stem for path in BOOKS_DIR.glob("*.txt"))


def _invalidate_results() -> None:
    for directory in (WEIGHTS_DIR, SIMILARITIES_DIR):
        if directory.exists():
            shutil.rmtree(directory)


def _clear_books_and_results() -> None:
    if BOOKS_DIR.exists():
        shutil.rmtree(BOOKS_DIR)
    _invalidate_results()


def _set_job(**values) -> None:
    with _JOB_LOCK:
        _JOB.update(values)


def _set_download_job(**values) -> None:
    with _DOWNLOAD_LOCK:
        _DOWNLOAD_JOB.update(values)


def _run_spark_job(job_id: str) -> None:
    try:
        _configure_java()
        import motor_spark

        def report_progress(progress: int, message: str) -> None:
            _set_job(progress=progress, message=message)

        total_libros, total_pares = motor_spark.calcular_vectores_y_similitudes(
            carpeta_libros=str(BOOKS_DIR),
            carpeta_pesos=str(WEIGHTS_DIR),
            carpeta_similitudes=str(SIMILARITIES_DIR),
            progress_callback=report_progress,
        )
        _set_job(
            id=job_id,
            state="completed",
            progress=100,
            message="Procesamiento completado correctamente.",
            total_libros=total_libros,
            total_pares=total_pares,
            error=None,
        )
    except Exception as exc:  # noqa: BLE001 - se reporta al cliente y al registro
        app.logger.exception("Falló el procesamiento de PySpark")
        _set_job(
            id=job_id,
            state="failed",
            progress=0,
            message="El procesamiento de PySpark falló.",
            error=str(exc),
        )


def _run_download_job(job_id: str, count: int) -> None:
    try:
        _set_download_job(
            id=job_id,
            state="running",
            progress=2,
            message="Consultando el Top 100 actual de Gutenberg...",
        )
        links, titles = programa.get_links(list(range(1, count + 1)))
        if not links:
            raise RuntimeError("No se pudo obtener el Top 100 actual de Gutenberg.")

        BOOKS_DIR.mkdir(parents=True, exist_ok=True)
        _invalidate_results()
        total = len(links)
        failures = []
        downloaded = 0
        _set_download_job(
            found_links=total,
            progress=5,
            message=f"Se encontraron {total} libros. Iniciando descargas...",
        )

        for index, (url, title) in enumerate(zip(links, titles), start=1):
            _set_download_job(
                current_book=title,
                progress=5 + int(((index - 1) / total) * 90),
                message=f"Descargando {index} de {total}: {title}",
                downloaded=downloaded,
            )
            ok, detail = programa.download_file(url, title, str(BOOKS_DIR))
            if ok:
                downloaded += 1
            else:
                failures.append({"book": title, "reason": detail})
            _set_download_job(
                progress=5 + int((index / total) * 90),
                downloaded=downloaded,
                failures=failures,
            )

        _set_download_job(
            id=job_id,
            state="completed",
            progress=100,
            message=f"Descarga terminada: {downloaded} de {total} libros.",
            current_book="",
            downloaded=downloaded,
            failures=failures,
            error=None,
        )
    except Exception as exc:  # noqa: BLE001 - se reporta al cliente y al registro
        app.logger.exception("Falló la descarga de libros")
        _set_download_job(
            id=job_id,
            state="failed",
            message="La descarga de libros falló.",
            error=str(exc),
        )


@app.after_request
def add_cors_headers(response):
    origin = os.environ.get("FRONTEND_ORIGIN", "*")
    response.headers["Access-Control-Allow-Origin"] = origin
    response.headers["Access-Control-Allow-Headers"] = "Content-Type"
    response.headers["Access-Control-Allow-Methods"] = "GET, POST, OPTIONS"
    return response


@app.get("/")
def index():
    return send_from_directory(FRONTEND_DIR, "index.html")


@app.get("/<path:filename>")
def frontend_file(filename: str):
    return send_from_directory(FRONTEND_DIR, filename)


@app.get("/api/health")
def health():
    return jsonify({"ok": True, "service": "recomendador-flask"})


@app.get("/api/export/books.csv")
def export_books_csv():
    rows = ["libro"] + [name.replace('"', '""') for name in _book_names()]
    content = "\ufeff" + "\n".join(f'"{row}"' for row in rows) + "\n"
    return Response(
        content,
        mimetype="text/csv",
        headers={"Content-Disposition": "attachment; filename=books.csv"},
    )


@app.get("/api/export/weights.csv")
def export_weights_csv():
    return _download_csv(WEIGHTS_DIR, "vectores_pesos.csv")


@app.get("/api/export/similarities.csv")
def export_similarities_csv():
    return _download_csv(SIMILARITIES_DIR, "similitudes.csv")


@app.get("/api/books")
def books():
    names = _book_names()
    weights_file = _csv_file(WEIGHTS_DIR)
    similarities_file = _csv_file(SIMILARITIES_DIR)
    weights_rows = len(pd.read_csv(weights_file)) if weights_file else 0
    similarity_rows = len(pd.read_csv(similarities_file)) if similarities_file else 0
    processed_books = 0
    if similarities_file:
        similarities = pd.read_csv(similarities_file)
        if "libro_a" in similarities.columns:
            processed_books = int(similarities["libro_a"].nunique())

    with _DOWNLOAD_LOCK:
        download_running = _DOWNLOAD_JOB["state"] == "running"
    with _JOB_LOCK:
        process_running = _JOB["state"] == "running"

    return jsonify(
        {
            "books": names,
            "book_count": len(names),
            "processed_books": processed_books,
            "weight_rows": weights_rows,
            "similarity_rows": similarity_rows,
            "ready_for_queries": weights_file is not None and similarities_file is not None,
            "download_running": download_running,
            "process_running": process_running,
        }
    )


@app.post("/api/download")
def download_books():
    payload = request.get_json(silent=True) or {}
    try:
        count = int(payload.get("count", 0))
    except (TypeError, ValueError):
        return jsonify({"error": "La cantidad debe ser un entero."}), 400

    if not 1 <= count <= 100:
        return jsonify({"error": "La cantidad debe estar entre 1 y 100."}), 400

    with _JOB_LOCK:
        if _JOB["state"] == "running":
            return jsonify({"error": "Espera a que termine el cálculo de PySpark antes de descargar."}), 409

    with _DOWNLOAD_LOCK:
        if _DOWNLOAD_JOB["state"] == "running":
            return jsonify({"error": "Ya hay una descarga en curso.", "job": dict(_DOWNLOAD_JOB)}), 409
        job_id = str(uuid.uuid4())
        _DOWNLOAD_JOB.update(
            {
                "id": job_id,
                "state": "running",
                "progress": 0,
                "message": "Preparando la descarga...",
                "requested": count,
                "found_links": 0,
                "downloaded": 0,
                "current_book": "",
                "failures": [],
                "error": None,
            }
        )

    worker = threading.Thread(target=_run_download_job, args=(job_id, count), daemon=True)
    worker.start()
    with _DOWNLOAD_LOCK:
        return jsonify({"job": dict(_DOWNLOAD_JOB)}), 202


@app.get("/api/download/status")
def download_status():
    with _DOWNLOAD_LOCK:
        return jsonify({"job": dict(_DOWNLOAD_JOB)})


@app.post("/api/books/clear")
def clear_books():
    with _DOWNLOAD_LOCK:
        if _DOWNLOAD_JOB["state"] == "running":
            return jsonify({"error": "Espera a que termine la descarga antes de borrar los libros."}), 409
    with _JOB_LOCK:
        if _JOB["state"] == "running":
            return jsonify({"error": "Espera a que termine el cálculo antes de borrar los libros."}), 409

    _clear_books_and_results()
    _set_download_job(
        id=None,
        state="idle",
        progress=0,
        message="Aún no se ha iniciado una descarga.",
        requested=0,
        found_links=0,
        downloaded=0,
        current_book="",
        failures=[],
        error=None,
    )
    _set_job(
        id=None,
        state="idle",
        progress=0,
        message="Aún no se ha ejecutado el procesamiento.",
        total_libros=0,
        total_pares=0,
        error=None,
    )
    return jsonify({"message": "Se borraron los libros y los resultados guardados."})


@app.post("/api/process")
def process_books():
    if not _book_names():
        return jsonify({"error": "No hay archivos TXT en Books/."}), 400

    with _DOWNLOAD_LOCK:
        if _DOWNLOAD_JOB["state"] == "running":
            return jsonify({"error": "Espera a que termine la descarga antes de calcular."}), 409

    with _JOB_LOCK:
        if _JOB["state"] == "running":
            return jsonify({"error": "Ya hay un procesamiento en curso.", "job": _JOB}), 409
        job_id = str(uuid.uuid4())
        _JOB.update(
            {
                "id": job_id,
                "state": "running",
                "progress": 0,
                "message": "PySpark está calculando los vectores y las similitudes.",
                "total_libros": 0,
                "total_pares": 0,
                "error": None,
            }
        )

    worker = threading.Thread(target=_run_spark_job, args=(job_id,), daemon=True)
    worker.start()
    return jsonify({"job": _JOB}), 202


@app.get("/api/process/status")
def process_status():
    with _JOB_LOCK:
        return jsonify({"job": dict(_JOB)})


@app.get("/api/words")
def representative_words():
    book = request.args.get("book", "")
    try:
        count = int(request.args.get("count", "10"))
    except ValueError:
        return jsonify({"error": "La cantidad de palabras debe ser un entero."}), 400
    if not book or not 1 <= count <= 50:
        return jsonify({"error": "Indica un libro y una cantidad entre 1 y 50."}), 400

    weights_file = _csv_file(WEIGHTS_DIR)
    if weights_file is None:
        return jsonify({"error": "No existen vectores guardados. Ejecuta el procesamiento."}), 404

    data = pd.read_csv(weights_file)
    result = (
        data[data["doc"] == book]
        .sort_values("peso", ascending=False)
        .head(count)
        .loc[:, ["palabra", "peso"]]
    )
    return jsonify({"book": book, "words": result.to_dict(orient="records")})


@app.get("/api/recommendations")
def recommendations():
    book = request.args.get("book", "")
    try:
        count = int(request.args.get("count", "5"))
    except ValueError:
        return jsonify({"error": "La cantidad de libros debe ser un entero."}), 400
    if not book or not 1 <= count <= 20:
        return jsonify({"error": "Indica un libro y una cantidad entre 1 y 20."}), 400

    similarities_file = _csv_file(SIMILARITIES_DIR)
    if similarities_file is None:
        return jsonify({"error": "No existe la matriz. Ejecuta el procesamiento."}), 404

    data = pd.read_csv(similarities_file)
    result = (
        data[(data["libro_a"] == book) & (data["libro_b"] != book)]
        .dropna(subset=["similitud"])
        .drop_duplicates(subset=["libro_b"])
        .sort_values("similitud", ascending=False)
        .head(count)
        .loc[:, ["libro_b", "similitud"]]
    )
    return jsonify({"book": book, "recommendations": result.to_dict(orient="records")})


if __name__ == "__main__":
    _configure_java()
    app.run(
        host=os.environ.get("HOST", "0.0.0.0"),
        port=int(os.environ.get("PORT", "5000")),
        debug=False,
    )
