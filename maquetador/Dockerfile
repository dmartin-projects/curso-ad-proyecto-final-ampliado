# syntax=docker/dockerfile:1
# maquetador/Dockerfile — el servidor gRPC del maquetador (módulo 118). Como el de estadísticas (85): uv, dos etapas,
# usuario sin privilegios. Lo propio: Pango, HarfBuzz y las fuentes de WeasyPrint, que solo necesita este servicio.
FROM python:3.13-slim AS builder
COPY --from=ghcr.io/astral-sh/uv:0.13 /uv /bin/
ENV UV_COMPILE_BYTECODE=1 UV_LINK_MODE=copy UV_PYTHON_DOWNLOADS=never
WORKDIR /app
RUN --mount=type=cache,target=/root/.cache/uv \
    --mount=type=bind,source=uv.lock,target=uv.lock \
    --mount=type=bind,source=pyproject.toml,target=pyproject.toml \
    uv sync --locked --no-install-project --no-dev

FROM python:3.13-slim AS runtime
# Los mismos paquetes de WeasyPrint que la imagen de Django (backend/Dockerfile, módulo 78)
RUN apt-get update && apt-get install -y --no-install-recommends \
        libpango-1.0-0 libpangoft2-1.0-0 libharfbuzz0b libharfbuzz-subset0 fonts-dejavu-core \
    && rm -rf /var/lib/apt/lists/*
RUN groupadd --system app && useradd --system --gid app --home /app app
WORKDIR /app
# XDG_CACHE_HOME: la caché de fontconfig (WeasyPrint) donde el usuario app puede escribir. MAQUETADOR_TLS_DIR (módulo
# 120): su certificado, su clave y la CA, en un volumen de solo lectura (Compose); sin ellos el servicio no arranca
ENV PATH="/app/.venv/bin:$PATH" PYTHONUNBUFFERED=1 PYTHONDONTWRITEBYTECODE=1 XDG_CACHE_HOME=/tmp/.cache \
    MAQUETADOR_DIRECCION=0.0.0.0:50051 MAQUETADOR_TLS_DIR=/run/tls
COPY --from=builder --chown=app:app /app/.venv /app/.venv
COPY --chown=app:app . /app
USER app
EXPOSE 50051
# grpc.health.v1 del propio contenedor (maquetador/salud.py), por el puerto de la salud (127.0.0.1:50052, sin TLS)
HEALTHCHECK --interval=30s --timeout=5s --start-period=15s --retries=3 CMD ["python", "-m", "maquetador.salud"]
CMD ["python", "-m", "maquetador.grpc"]
