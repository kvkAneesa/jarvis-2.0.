FROM node:22-bookworm-slim AS frontend
WORKDIR /build
COPY frontend/package*.json ./
RUN npm ci
COPY frontend/ ./
RUN npm run build

FROM python:3.12-slim
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1
WORKDIR /app
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt
RUN pip install --no-cache-dir vosk==0.3.45 || echo "Optional Vosk installation unavailable"
COPY scripts/install_voice_model.py /tmp/install_voice_model.py
RUN python /tmp/install_voice_model.py
COPY backend ./backend
COPY --from=frontend /build/dist ./frontend/dist
RUN useradd --create-home jarvis && mkdir -p data && chown -R jarvis:jarvis /app
USER jarvis
EXPOSE 8000
CMD ["sh", "-c", "exec python -m uvicorn backend.main:app --host 0.0.0.0 --port ${PORT:-8000}"]
