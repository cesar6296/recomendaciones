FROM python:3.12-slim-bookworm

ENV DEBIAN_FRONTEND=noninteractive \
    PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    JAVA_HOME=/usr/lib/jvm/java-17-openjdk-amd64 \
    PATH=/usr/lib/jvm/java-17-openjdk-amd64/bin:$PATH \
    RECOMMENDER_DATA_DIR=/data

RUN apt-get update \
    && apt-get install -y --no-install-recommends openjdk-17-jre-headless \
    && rm -rf /var/lib/apt/lists/*

WORKDIR /app

COPY requirements-backend.txt ./
RUN pip install --no-cache-dir -r requirements-backend.txt \
    && python -c "import nltk; nltk.download('stopwords', quiet=True)"

COPY server.py programa.py motor_spark.py ./
COPY frontend ./frontend

RUN mkdir -p /data/Books /data/vectores_pesos /data/similitudes

EXPOSE 5000
CMD ["python", "server.py"]
