FROM python:3.13-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    TREKK_STATE_DIR=/var/data \
    PORT=8000

WORKDIR /app
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt
COPY trekk ./trekk
COPY data ./data
COPY scripts ./scripts

RUN useradd --create-home --uid 10001 trekk && mkdir -p /var/data && chown -R trekk /var/data
USER trekk
VOLUME ["/var/data"]
EXPOSE 8000
HEALTHCHECK --interval=60s --timeout=5s --start-period=30s CMD python -c "import urllib.request,os;urllib.request.urlopen('http://127.0.0.1:%s/healthz'%os.environ.get('PORT','8000'),timeout=4)"
# one process: the in-app scheduler scrapes every TREKK_SCRAPE_INTERVAL_MIN minutes and sends alerts
CMD ["python", "-m", "trekk", "serve"]
