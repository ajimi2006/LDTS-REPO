# Single-service image: the FastAPI app also serves the built React app.
FROM node:22-slim AS web
WORKDIR /app/web
COPY web/package*.json ./
RUN npm ci
COPY web .
RUN npm run build

FROM python:3.13-slim
ENV APP_ENV=production PORT=4000 UPLOAD_DIR=/data/uploads PYTHONUNBUFFERED=1 PIP_NO_CACHE_DIR=1
WORKDIR /app
COPY backend/requirements.txt backend/requirements.txt
RUN pip install -r backend/requirements.txt
COPY backend/app backend/app
COPY supabase supabase
COPY --from=web /app/web/dist web/dist
RUN useradd -m ldts && mkdir -p /data/uploads && chown -R ldts:ldts /data /app
USER ldts
WORKDIR /app/backend
EXPOSE 4000
# Pending migrations (supabase/migrations/*.sql) are applied automatically on start.
CMD ["sh", "-c", "uvicorn app.main:app --host 0.0.0.0 --port ${PORT} --proxy-headers --forwarded-allow-ips='*'"]
