# syntax=docker/dockerfile:1
# backend/Dockerfile — una imagen para web, workers, beat, tasks-worker y migrate (módulos 64 y 83)

############ Etapa 1: dependencias ############
FROM python:3.13-slim AS builder
COPY --from=ghcr.io/astral-sh/uv:0.13 /uv /uvx /bin/
ENV UV_COMPILE_BYTECODE=1 UV_LINK_MODE=copy UV_PYTHON_DOWNLOADS=never
WORKDIR /app

RUN --mount=type=cache,target=/root/.cache/uv \
    --mount=type=bind,source=uv.lock,target=uv.lock \
    --mount=type=bind,source=pyproject.toml,target=pyproject.toml \
    uv sync --locked --no-install-project --no-dev

############ Módulo 86b: la Lambda que lee los tickets (docker build --target lambda) ############
# Antes que la imagen final a propósito: sin --target, Docker construye la ÚLTIMA etapa, y esa es la de la web.
FROM builder AS builder-lambda
RUN --mount=type=cache,target=/root/.cache/uv \
    --mount=type=bind,source=uv.lock,target=uv.lock \
    --mount=type=bind,source=pyproject.toml,target=pyproject.toml \
    uv sync --locked --no-install-project --no-dev --group lambda

FROM python:3.13-slim AS lambda
# Solo el OCR: ni WeasyPrint, ni el modelo de embeddings (la Lambda no los usa, y cada MB es arranque en frío)
RUN apt-get update && apt-get install -y --no-install-recommends tesseract-ocr tesseract-ocr-spa libpq5 \
    && rm -rf /var/lib/apt/lists/*
WORKDIR /app
# Lambda monta el sistema de archivos de solo lectura salvo /tmp: las cachés y los temporales de Tesseract, ahí
ENV PATH="/app/.venv/bin:$PATH" PYTHONUNBUFFERED=1 PYTHONDONTWRITEBYTECODE=1 XDG_CACHE_HOME=/tmp/.cache \
    DJANGO_SETTINGS_MODULE=config.settings.lambda_
COPY --from=builder-lambda /app/.venv /app/.venv
COPY . /app
# El Runtime Interface Client habla con la API de Lambda: así una imagen propia (Debian, con Tesseract) es una Lambda
ENTRYPOINT ["python", "-m", "awslambdaric"]
CMD ["tickets.infrastructure.lambda_.handler.manejar"]

############ Etapa 2: imagen final ############
FROM python:3.13-slim AS runtime

# libpq (psycopg), pango/harfbuzz (WeasyPrint, módulo 78), Tesseract en español (OCR, módulo 74)
RUN apt-get update && apt-get install -y --no-install-recommends \
        libpq5 libpango-1.0-0 libpangoft2-1.0-0 libharfbuzz0b libharfbuzz-subset0 fonts-dejavu-core \
        tesseract-ocr tesseract-ocr-spa curl \
    && rm -rf /var/lib/apt/lists/*

RUN groupadd --system app && useradd --system --gid app --home /app app
WORKDIR /app

ENV PATH="/app/.venv/bin:$PATH" \
    PYTHONUNBUFFERED=1 \
    PYTHONDONTWRITEBYTECODE=1 \
    XDG_CACHE_HOME=/tmp/.cache \
    DJANGO_SETTINGS_MODULE=config.settings.prod

# Por capas, de lo que menos cambia a lo que más: las dependencias, el modelo y, al final, el código. Una versión
# nueva solo construye y sube la capa del código (unos MB); las otras dos ya están en el registro y en la máquina.
COPY --from=builder --chown=app:app /app/.venv /app/.venv

# Módulo 100: el modelo de embeddings, DENTRO de la imagen (≈ 240 MB): el contenedor no lo descarga al arrancar ni
# depende de Hugging Face en producción. Sin modelo (ASISTENTE_EMBEDDINGS vacío), la búsqueda en la ayuda va por texto
# /tmp en tmpfs durante el paso: Hugging Face y onnxruntime escriben como root en XDG_CACHE_HOME (/tmp/.cache), y si
# eso quedara en la imagen, el usuario app no podría crear ahí la caché de fontconfig (WeasyPrint)
# El nombre del modelo, aquí y no en settings, porque esta capa va antes que el código: es el mismo que el valor
# por defecto de ASISTENTE_EMBEDDINGS en settings, y en la imagen manda esta variable.
ENV ASISTENTE_EMBEDDINGS=sentence-transformers/paraphrase-multilingual-MiniLM-L12-v2 \
    ASISTENTE_EMBEDDINGS_CACHE=/app/.cache/embeddings
RUN --mount=type=tmpfs,target=/tmp python -c "import os; from fastembed import TextEmbedding; \
TextEmbedding(model_name=os.environ['ASISTENTE_EMBEDDINGS'], cache_dir=os.environ['ASISTENTE_EMBEDDINGS_CACHE'])" \
    && chown -R app:app /app/.cache

COPY --chown=app:app . /app

# Estáticos en el build (los de DRF y drf-spectacular; los sirve WhiteNoise). Sin traducciones que compilar:
# si añades locale/, añade aquí compilemessages (y gettext arriba).
RUN DJANGO_SETTINGS_MODULE=config.settings.build python manage.py collectstatic --noinput

USER app
EXPOSE 8000

HEALTHCHECK --interval=30s --timeout=5s --start-period=20s --retries=3 \
  CMD curl -fsS http://localhost:8000/health/live/ || exit 1

# ASGI: API, WebSockets (Channels) y descargas en el mismo servidor. --no-control-socket: el socket de gunicornc
# (gunicorn 25.1+) iría a ~/.gunicorn, dentro de /app, donde el usuario app no escribe; y los procesos ya los gestiona
# Docker (reinicios, réplicas, límite de memoria): cambiar los workers en caliente no está previsto
CMD ["gunicorn", "config.asgi:application", \
     "--worker-class", "uvicorn_worker.UvicornWorker", \
     "--bind", "0.0.0.0:8000", "--workers", "3", \
     "--max-requests", "1000", "--max-requests-jitter", "100", \
     "--graceful-timeout", "30", "--access-logfile", "-", \
     "--no-control-socket"]
