FROM python:3.12-slim
RUN apt-get update && apt-get install -y --no-install-recommends ffmpeg && rm -rf /var/lib/apt/lists/*
WORKDIR /srv
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt
COPY app ./app
COPY cli.py dotenv_lite.py ./
ENV PORT=8080 DATA_DIR=/data
CMD exec uvicorn app.web:app --host 0.0.0.0 --port ${PORT} --proxy-headers --forwarded-allow-ips='*'
