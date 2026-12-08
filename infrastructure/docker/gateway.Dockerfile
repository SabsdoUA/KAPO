# Bootstrap passes the tooling image built for the same stack (local or test).
ARG BACKEND_IMAGE=kapo-backend:local
FROM ${BACKEND_IMAGE}
LABEL io.kapo.frontend="approved"
USER root
COPY artifacts/frontend-active/ /app/frontend/
COPY frontend/approved-build.sha256 /app/approved-build.sha256
RUN cd /app/frontend \
    && test -s index.html \
    && sed 's/\r$//' /app/approved-build.sha256 > /tmp/approved-build.sha256 \
    && sha256sum --check --strict --quiet /tmp/approved-build.sha256 \
    && test "$(find . -type f | wc -l)" -eq "$(wc -l < /tmp/approved-build.sha256)" \
    && test -z "$(find . -type l -print -quit)" \
    && rm /tmp/approved-build.sha256
USER kapo
