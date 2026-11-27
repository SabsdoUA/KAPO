FROM python:3.13-slim@sha256:09a17cad02668ae61ece136b4fd36ac3849e14f670ebedb637ea3e15580525bc
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1
WORKDIR /app
# Keep the hashed runtime layer independent of application source and service selection.
COPY infrastructure/docker/requirements.lock /tmp/requirements.lock
RUN pip install --no-cache-dir --require-hashes -r /tmp/requirements.lock \
    && useradd --create-home --uid 10001 kapo
COPY packages/service-support ./packages/service-support
ARG SERVICE=identity
COPY backend/${SERVICE} ./backend/${SERVICE}
RUN pip install --no-cache-dir --no-deps ./packages/service-support ./backend/${SERVICE}
COPY infrastructure/compose/database-init.sql /app/database-init.sql
USER kapo
# A service must supply kapo.asgi before it is activated in Compose.
CMD ["uvicorn", "kapo.asgi:application", "--host", "0.0.0.0", "--port", "8000"]
