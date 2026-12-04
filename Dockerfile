# Stage 1: Build frontend assets
FROM node:22-slim@sha256:be979e5523c76fa4d5ca4ebd3099078f220aa47ec39c48ad5b5df9314debd6eb AS web-builder
WORKDIR /app/src/web
COPY src/web/package.json src/web/package-lock.json ./
RUN npm ci --no-audit --no-fund
COPY src/web/ ./
RUN npm run build

# Stage 2: Python 3.11 runtime
FROM python:3.11-slim@sha256:7032841967d07aa3353905945dc186901c89b6b319c61425f4439f677a4a8a34 AS runtime
ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PYTHONPATH=/app/src \
    TRUSTPRICE_WEB_DIST=/app/src/web/dist

WORKDIR /app

COPY requirements.lock ./
RUN pip install --no-cache-dir --require-hashes -r requirements.lock

COPY pyproject.toml ./
COPY src/trustprice ./src/trustprice
COPY tests ./tests
COPY docs ./docs
COPY examples ./examples
COPY README.md SUBMISSION.md ./
COPY --from=web-builder /app/src/web/dist ./src/web/dist

EXPOSE 8000

CMD ["sh", "-c", "python -m trustprice.eval_sample && exec uvicorn trustprice.api.app:app --host 0.0.0.0 --port 8000"]
