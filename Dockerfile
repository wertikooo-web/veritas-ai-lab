FROM node:22-bookworm-slim AS yt_js_runtime
FROM python:3.11-slim
COPY --from=yt_js_runtime /usr/local/bin/node /usr/local/bin/node
RUN apt-get update && apt-get install -y --no-install-recommends ffmpeg libgomp1 libgl1 libglib2.0-0 && rm -rf /var/lib/apt/lists/*
WORKDIR /app
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt
RUN node --version && yt-dlp --version && python -c "import yt_dlp_ejs"
COPY app.py youtube_ingest.py index.html monitor.js monitor.css media_timeline.py visual.py research_features.py visual_embeddings.py feature_vector.py ./
RUN python -c "import urllib.request; urllib.request.urlretrieve('https://storage.googleapis.com/mediapipe-models/face_landmarker/face_landmarker/float16/1/face_landmarker.task','/app/face_landmarker.task')"
ENV WHISPER_MODEL=small
CMD ["sh","-c","uvicorn app:app --host 0.0.0.0 --port ${PORT:-8000}"]
