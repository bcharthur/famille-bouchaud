FROM python:3.12-slim-bookworm
ENV PYTHONUNBUFFERED=1 PYTHONDONTWRITEBYTECODE=1 PIP_NO_CACHE_DIR=1 HOME=/tmp LANG=C.UTF-8
RUN apt-get update && apt-get install -y --no-install-recommends \
    ca-certificates tesseract-ocr tesseract-ocr-fra tesseract-ocr-eng \
    fonts-dejavu-core libgomp1 \
    && rm -rf /var/lib/apt/lists/*
WORKDIR /opt/app
COPY requirements.txt .
RUN python -m pip install -r requirements.txt
COPY genealogie/ genealogie/
COPY tests/ tests/
COPY docker/ docker/
COPY scripts/ scripts/
COPY index.html app.js style.css Famille_Bouchaud.html ./
RUN mkdir -p data config preuves \
    && python -m compileall -q genealogie tests docker \
    && python -m unittest discover -s tests -v \
    && python -m genealogie doctor
USER 1000:1000
ENTRYPOINT ["python", "docker/run.py"]
CMD ["investigation"]
