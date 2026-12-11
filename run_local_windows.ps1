$ErrorActionPreference = "Stop"
Set-Location -LiteralPath $PSScriptRoot

if (-not (Get-Command py -ErrorAction SilentlyContinue) -and -not (Get-Command python -ErrorAction SilentlyContinue)) {
    throw "No se encontró Python. Instala Python 3.11 o 3.12 y vuelve a intentarlo."
}

if (-not (Get-Command java -ErrorAction SilentlyContinue)) {
    throw "No se encontró Java. Instala Java 17 o 21 y vuelve a intentarlo."
}

$venvPython = Join-Path $PSScriptRoot ".venv\Scripts\python.exe"
if (-not (Test-Path $venvPython)) {
    if (Get-Command py -ErrorAction SilentlyContinue) {
        py -3.12 -m venv (Join-Path $PSScriptRoot ".venv")
        if ($LASTEXITCODE -ne 0) {
            py -3.11 -m venv (Join-Path $PSScriptRoot ".venv")
        }
    } else {
        python -m venv (Join-Path $PSScriptRoot ".venv")
    }
}

if (-not (Test-Path $venvPython)) {
    throw "No se pudo crear el entorno virtual. Instala Python 3.11 o 3.12 y vuelve a intentarlo."
}

& $venvPython -m pip install --upgrade pip
& $venvPython -m pip install -r (Join-Path $PSScriptRoot "requirements.txt")
& $venvPython -c "import nltk; nltk.download('stopwords', quiet=True)"
& $venvPython -m streamlit run (Join-Path $PSScriptRoot "app.py")
