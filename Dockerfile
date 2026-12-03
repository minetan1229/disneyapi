FROM python:3.11-slim

WORKDIR /app

# Install Noto CJK font so Japanese attraction names render cleanly in PNG graphs
RUN apt-get update && \
    apt-get install -y --no-install-recommends fonts-noto-cjk && \
    rm -rf /var/lib/apt/lists/*

COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

COPY app ./app
COPY scripts ./scripts

ENV DISNEYAPI_DB_PATH=/app/data/disneyapi.db
ENV DISNEYAPI_POLL_INTERVAL_SECONDS=300
ENV DISNEYAPI_ENABLE_SCHEDULER=true

EXPOSE 8000

CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000"]
