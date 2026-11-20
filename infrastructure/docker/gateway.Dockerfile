FROM kapo-backend:local
USER root
COPY frontend/dist /app/frontend
USER kapo
