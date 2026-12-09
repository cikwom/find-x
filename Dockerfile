FROM python:3.12-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1 \
    UPLOAD_DIR=/srv/findx/uploads \
    PRIVATE_EVIDENCE_DIR=/srv/findx/private-evidence \
    FORWARDED_ALLOW_IPS=127.0.0.1

WORKDIR /app

RUN groupadd --system findx \
    && useradd --system --gid findx --home-dir /app --shell /usr/sbin/nologin findx \
    && mkdir -p /srv/findx/uploads /srv/findx/private-evidence \
    && chown -R findx:findx /app /srv/findx

COPY requirements.txt ./
RUN python -m pip install --upgrade pip \
    && python -m pip install -r requirements.txt

COPY --chown=findx:findx app ./app
COPY --chown=findx:findx migrations ./migrations
COPY --chown=findx:findx alembic.ini ./

USER findx

EXPOSE 8000

HEALTHCHECK --interval=30s --timeout=5s --start-period=20s --retries=3 \
    CMD python -c "import urllib.request; urllib.request.urlopen('http://127.0.0.1:8000/health', timeout=3)"

# The backend is not host-published; in Compose it is reachable only on the
# private app network through the frontend reverse proxy. Trust forwarded
# client IP/proto headers from that network so API rate limits see real clients.
CMD ["sh", "-c", "alembic upgrade head && exec uvicorn app.main:app --host 0.0.0.0 --port 8000 --proxy-headers --forwarded-allow-ips=$FORWARDED_ALLOW_IPS"]
