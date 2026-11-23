FROM python:3.12-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1 \
    DATA_DIR=/data

WORKDIR /srv

# Dépendances d'abord : cette couche est mise en cache tant que requirements.txt ne change pas.
COPY requirements.txt .
RUN pip install -r requirements.txt

COPY app ./app
COPY scripts ./scripts

# Chart.js est embarqué dans l'image (aucun CDN à l'exécution).
RUN python scripts/fetch_vendor.py

# Utilisateur non-root. docker-compose le remplace par votre UID:GID pour écrire dans ./data.
RUN useradd --system --uid 10001 --no-create-home banque \
 && mkdir -p /data && chown banque /data
USER banque

VOLUME /data
EXPOSE 8000

HEALTHCHECK --interval=30s --timeout=5s --start-period=10s --retries=3 \
  CMD python -c "import urllib.request; urllib.request.urlopen('http://127.0.0.1:8000/api/health', timeout=3)"

# 1 seul worker : SQLite (WAL) gère très bien la charge d'un usage personnel,
# et le compteur anti brute-force reste cohérent.
CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000", "--no-server-header"]
