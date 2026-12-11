const API_BASE_URL = window.RECOMMENDER_API_URL || "";
let latestBooksState = {
  book_count: 0,
  ready_for_queries: false,
  download_running: false,
  process_running: false,
};

const $ = (id) => document.getElementById(id);

function showNotice(message, kind = "") {
  const notice = $("notice");
  notice.textContent = message;
  notice.className = `notice ${kind}`;
  notice.hidden = !message;
}

async function api(path, options = {}) {
  const response = await fetch(`${API_BASE_URL}${path}`, {
    headers: { "Content-Type": "application/json", ...(options.headers || {}) },
    ...options,
  });
  const payload = await response.json().catch(() => ({}));
  if (!response.ok) throw new Error(payload.error || "La solicitud no pudo completarse.");
  return payload;
}

function fillBookSelectors(books) {
  for (const id of ["words-book", "recommend-book"]) {
    const select = $(id);
    const previous = select.value;
    select.replaceChildren();
    books.forEach((book) => {
      const option = document.createElement("option");
      option.value = book;
      option.textContent = book;
      select.append(option);
    });
    if (books.includes(previous)) select.value = previous;
  }
}

function updateFlowState(data) {
  latestBooksState = { ...latestBooksState, ...data };
  const hasBooks = Number(data.book_count) > 0;
  const downloadRunning = Boolean(data.download_running);
  const processRunning = Boolean(data.process_running);
  const readyForQueries = Boolean(data.ready_for_queries) && !downloadRunning && !processRunning;

  $("process-button").disabled = !hasBooks || downloadRunning || processRunning;
  $("books-csv-button").disabled = !hasBooks || downloadRunning || processRunning;
  for (const id of ["weights-csv-button", "similarities-csv-button"]) {
    $(id).disabled = !readyForQueries;
  }
  for (const id of ["words-book", "words-count", "words-button", "recommend-book", "recommend-count", "recommend-button"]) {
    $(id).disabled = !readyForQueries;
  }

  let lockMessage = "";
  if (downloadRunning) lockMessage = "Espera a que termine la descarga.";
  else if (processRunning) lockMessage = "El Paso 2 está calculando los resultados.";
  else if (!hasBooks) lockMessage = "Primero descarga libros en el Paso 1.";
  else if (!readyForQueries) lockMessage = "Ejecuta el Paso 2 para habilitar esta sección.";

  for (const id of ["words-lock", "recommend-lock"]) {
    const lock = $(id);
    lock.textContent = lockMessage;
    lock.hidden = readyForQueries;
  }
}

async function loadBooks() {
  const data = await api("/api/books");
  $("book-count").textContent = data.book_count;
  $("weight-count").textContent = data.weight_rows;
  $("similarity-count").textContent = data.similarity_rows;
  fillBookSelectors(data.books);
  updateFlowState(data);
}

function renderTable(target, headers, rows) {
  const result = $(target);
  result.replaceChildren();
  if (!rows.length) {
    result.innerHTML = '<p class="empty">No hay resultados para mostrar.</p>';
    return;
  }
  const table = document.createElement("table");
  const head = document.createElement("thead");
  const headRow = document.createElement("tr");
  headers.forEach((header) => {
    const cell = document.createElement("th");
    cell.textContent = header;
    headRow.append(cell);
  });
  head.append(headRow);
  table.append(head);
  const body = document.createElement("tbody");
  rows.forEach((row) => {
    const tr = document.createElement("tr");
    row.forEach((value) => {
      const cell = document.createElement("td");
      cell.textContent = value;
      tr.append(cell);
    });
    body.append(tr);
  });
  table.append(body);
  result.append(table);
}

function csvCell(value) {
  return `"${String(value ?? "").replaceAll('"', '""')}"`;
}

function downloadClientCsv(filename, headers, rows) {
  const content = "\ufeff" + [headers, ...rows].map((row) => row.map(csvCell).join(",")).join("\r\n") + "\r\n";
  const blob = new Blob([content], { type: "text/csv;charset=utf-8" });
  const url = URL.createObjectURL(blob);
  const link = document.createElement("a");
  link.href = url;
  link.download = filename;
  document.body.append(link);
  link.click();
  link.remove();
  URL.revokeObjectURL(url);
}

async function downloadCsvFile(path, filename) {
  try {
    const response = await fetch(`${API_BASE_URL}${path}`);
    if (!response.ok) {
      const payload = await response.json().catch(() => ({}));
      throw new Error(payload.error || "El CSV todavía no está disponible.");
    }
    const blob = await response.blob();
    const url = URL.createObjectURL(blob);
    const link = document.createElement("a");
    link.href = url;
    link.download = filename;
    document.body.append(link);
    link.click();
    link.remove();
    URL.revokeObjectURL(url);
    showNotice(`${filename} descargado correctamente.`, "success");
  } catch (error) {
    showNotice(error.message, "error");
  }
}

function renderResultCsvButton(target, filename, headers, rows, label) {
  const result = $(target);
  const button = document.createElement("button");
  button.className = "secondary result-csv-button";
  button.textContent = label;
  button.addEventListener("click", () => downloadClientCsv(filename, headers, rows));
  result.append(button);
}

function renderBarChart(target, items, labelKey, valueKey, color, formatter) {
  const chart = $(target);
  chart.replaceChildren();
  if (!items.length) {
    chart.hidden = true;
    return;
  }

  chart.hidden = false;
  const title = document.createElement("h3");
  title.textContent = "Gráfica";
  chart.append(title);
  const max = Math.max(...items.map((item) => Number(item[valueKey]) || 0), 0.0001);
  items.forEach((item) => {
    const value = Number(item[valueKey]) || 0;
    const row = document.createElement("div");
    row.className = "chart-row";
    const label = document.createElement("span");
    label.className = "chart-label";
    label.textContent = item[labelKey];
    label.title = item[labelKey];
    const track = document.createElement("div");
    track.className = "chart-track";
    const fill = document.createElement("div");
    fill.className = `chart-fill ${color}`;
    fill.style.width = `${Math.max(2, (value / max) * 100)}%`;
    track.append(fill);
    const amount = document.createElement("strong");
    amount.className = "chart-value";
    amount.textContent = formatter(value);
    row.append(label, track, amount);
    chart.append(row);
  });
}

function updateProgress(prefix, job) {
  const progress = Math.max(0, Math.min(100, Number(job.progress) || 0));
  const box = $(`${prefix}-progress-box`);
  const bar = $(`${prefix}-progress-bar`);
  const value = $(`${prefix}-progress-value`);
  const label = $(`${prefix}-progress-label`);
  const track = bar.parentElement;
  box.hidden = false;
  bar.style.width = `${progress}%`;
  value.textContent = `${progress}%`;
  label.textContent = job.message || "Procesando...";
  track.setAttribute("aria-valuenow", String(progress));
}

async function downloadBooks() {
  const button = $("download-button");
  const clearButton = $("clear-button");
  const status = $("download-status");
  button.disabled = true;
  clearButton.disabled = true;
  updateFlowState({ ...latestBooksState, download_running: true, ready_for_queries: false });
  updateProgress("download", { progress: 0, message: "Preparando la descarga..." });
  status.textContent = "La descarga comenzará en unos segundos.";
  try {
    const count = Number($("download-count").value);
    await api("/api/download", { method: "POST", body: JSON.stringify({ count }) });
    await pollDownload(status, button);
  } catch (error) {
    showNotice(error.message, "error");
    status.textContent = error.message;
    await loadBooks().catch(() => updateFlowState({ ...latestBooksState, download_running: false }));
  } finally {
    if (button.disabled) button.disabled = false;
    clearButton.disabled = false;
  }
}

async function pollDownload(status, button) {
  const data = await api("/api/download/status");
  const job = data.job;
  updateProgress("download", job);
  status.textContent = job.message;
  if (job.state === "running") {
    window.setTimeout(() => pollDownload(status, button).catch((error) => {
      status.textContent = error.message;
      showNotice(error.message, "error");
      button.disabled = false;
      loadBooks().catch(() => updateFlowState({ ...latestBooksState, download_running: false }));
    }), 1000);
    return;
  }
  button.disabled = false;
  if (job.state === "completed") {
    const kind = job.failures.length ? "error" : "success";
    showNotice(`Libros descargados: ${job.downloaded} de ${job.found_links}.`, kind);
    await loadBooks();
  } else if (job.state === "failed") {
    showNotice(job.error || "La descarga no pudo completarse.", "error");
  }
}

async function clearBooks() {
  const button = $("clear-button");
  if (!window.confirm("¿Borrar todos los libros de Books y los resultados calculados?")) return;

  button.disabled = true;
  updateFlowState({ ...latestBooksState, download_running: true, process_running: true, ready_for_queries: false });
  showNotice("Borrando libros y resultados guardados...");
  try {
    const data = await api("/api/books/clear", { method: "POST" });
    showNotice(data.message, "success");
    $("download-progress-box").hidden = true;
    $("process-progress-box").hidden = true;
    $("download-status").textContent = "";
    $("process-status").textContent = "";
    $("words-result").replaceChildren();
    $("recommend-result").replaceChildren();
    await loadBooks();
  } catch (error) {
    showNotice(error.message, "error");
    await loadBooks().catch(() => {});
  } finally {
    button.disabled = false;
  }
}

async function processBooks() {
  const button = $("process-button");
  const status = $("process-status");
  button.disabled = true;
  updateFlowState({ ...latestBooksState, process_running: true, ready_for_queries: false });
  updateProgress("process", { progress: 0, message: "Iniciando PySpark..." });
  status.textContent = "Iniciando PySpark...";
  try {
    await api("/api/process", { method: "POST" });
    await pollProcess(status, button);
  } catch (error) {
    status.textContent = error.message;
    showNotice(error.message, "error");
    button.disabled = false;
    await loadBooks().catch(() => updateFlowState({ ...latestBooksState, process_running: false }));
  }
}

async function pollProcess(status, button) {
  const data = await api("/api/process/status");
  const job = data.job;
  updateProgress("process", job);
  status.textContent = job.message;
  if (job.state === "running") {
    window.setTimeout(() => pollProcess(status, button).catch((error) => {
      status.textContent = error.message;
      button.disabled = false;
      loadBooks().catch(() => updateFlowState({ ...latestBooksState, process_running: false }));
    }), 2000);
    return;
  }
  button.disabled = false;
  if (job.state === "completed") {
    showNotice(`${job.total_libros} libros procesados y ${job.total_pares} pares calculados.`, "success");
    await loadBooks();
  } else if (job.state === "failed") {
    showNotice(job.error || "PySpark no pudo completar el procesamiento.", "error");
    await loadBooks();
  }
}

async function showWords() {
  try {
    const book = encodeURIComponent($("words-book").value);
    const count = Number($("words-count").value);
    const data = await api(`/api/words?book=${book}&count=${count}`);
    const csvRows = data.words.map((item) => [item.palabra, Number(item.peso).toFixed(6)]);
    renderTable("words-result", ["Palabra", "Peso TF-IDF"], data.words.map((item) => [item.palabra, Number(item.peso).toFixed(4)]));
    renderResultCsvButton("words-result", "palabras_representativas.csv", ["Palabra", "Peso TF-IDF"], csvRows, "Descargar palabras (.csv)");
    renderBarChart("words-chart", data.words, "palabra", "peso", "blue", (value) => value.toFixed(4));
  } catch (error) { showNotice(error.message, "error"); }
}

async function showRecommendations() {
  try {
    const book = encodeURIComponent($("recommend-book").value);
    const count = Number($("recommend-count").value);
    const data = await api(`/api/recommendations?book=${book}&count=${count}`);
    const csvRows = data.recommendations.map((item) => [item.libro_b, Number(item.similitud).toFixed(6)]);
    renderTable("recommend-result", ["Libro recomendado", "Similitud"], data.recommendations.map((item) => [item.libro_b, `${(Number(item.similitud) * 100).toFixed(2)}%`]));
    renderResultCsvButton("recommend-result", "recomendaciones.csv", ["Libro recomendado", "Similitud"], csvRows, "Descargar recomendaciones (.csv)");
    renderBarChart("recommend-chart", data.recommendations, "libro_b", "similitud", "green", (value) => `${(value * 100).toFixed(2)}%`);
  } catch (error) { showNotice(error.message, "error"); }
}

$("download-button").addEventListener("click", downloadBooks);
$("clear-button").addEventListener("click", clearBooks);
$("process-button").addEventListener("click", processBooks);
$("words-button").addEventListener("click", showWords);
$("recommend-button").addEventListener("click", showRecommendations);
$("books-csv-button").addEventListener("click", () => downloadCsvFile("/api/export/books.csv", "books.csv"));
$("weights-csv-button").addEventListener("click", () => downloadCsvFile("/api/export/weights.csv", "vectores_pesos.csv"));
$("similarities-csv-button").addEventListener("click", () => downloadCsvFile("/api/export/similarities.csv", "similitudes.csv"));
loadBooks().catch((error) => showNotice(error.message, "error"));
