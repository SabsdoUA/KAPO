FROM python:3.13-slim@sha256:09a17cad02668ae61ece136b4fd36ac3849e14f670ebedb637ea3e15580525bc
ARG SERVICE=identity
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1
WORKDIR /app
COPY pyproject.toml uv.lock ./
COPY packages/service-support ./packages/service-support
COPY backend ./backend
# Export the selected service's locked requirements before building this image.
COPY infrastructure/docker/requirements.lock /tmp/requirements.lock
COPY infrastructure/compose/database-init.sql /app/database-init.sql
RUN pip install --no-cache-dir --require-hashes -r /tmp/requirements.lock \
    && pip install --no-cache-dir --no-deps ./packages/service-support ./backend/${SERVICE} \
    && useradd --create-home --uid 10001 kapo
USER kapo
# A service must supply kapo.asgi before it is activated in Compose.
CMD ["uvicorn", "kapo.asgi:application", "--host", "0.0.0.0", "--port", "8000"]
