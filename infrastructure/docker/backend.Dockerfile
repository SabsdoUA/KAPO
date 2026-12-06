FROM python:3.13-slim@sha256:09a17cad02668ae61ece136b4fd36ac3849e14f670ebedb637ea3e15580525bc
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 PIP_DISABLE_PIP_VERSION_CHECK=1 PIP_ROOT_USER_ACTION=ignore
WORKDIR /app
# Keep the hashed runtime layer independent of application source and service selection.
COPY infrastructure/docker/requirements.lock /tmp/requirements.lock
# The pip cache mount stays outside the image and reuses downloads, including build backends.
RUN --mount=type=cache,target=/root/.cache/pip,sharing=locked \
    pip install --require-hashes -r /tmp/requirements.lock \
    && useradd --create-home --uid 10001 kapo
COPY packages/service-support ./packages/service-support
RUN --mount=type=cache,target=/root/.cache/pip,sharing=locked \
    pip install --no-deps ./packages/service-support
ARG SERVICE=identity
COPY backend/${SERVICE} ./backend/${SERVICE}
RUN --mount=type=cache,target=/root/.cache/pip,sharing=locked \
    pip install --no-deps ./backend/${SERVICE}
COPY infrastructure/compose/database-init.sql /app/database-init.sql
USER kapo
# A service must supply kapo.asgi before it is activated in Compose.
CMD ["uvicorn", "kapo.asgi:application", "--host", "0.0.0.0", "--port", "8000"]
