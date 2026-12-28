"""Fetch a bounded, authorized YouTube fragment without logging credentials."""
from pathlib import Path
import logging
import math
import os
import re
import subprocess

MAX_BYTES = 100 * 1024 * 1024
TIMEOUT_SECONDS = 180
logger = logging.getLogger("uvicorn.error")
_MESSAGES = {
    "access_required": "YouTube требует вход или ограничивает доступ к этому видео. Загрузите разрешённую локальную копию.",
    "unavailable": "YouTube сообщает, что видео недоступно. Проверьте ссылку и доступность ролика; можно загрузить разрешённый файл.",
    "live": "Прямой эфир пока не поддерживается. Используйте завершённую запись или локальный файл.",
    "runtime": "Загрузчику не удалось обработать формат YouTube. Проверьте конфигурацию сервера.",
    "formats": "YouTube не предоставил подходящий видеоформат до 480p. Попробуйте другую ссылку или локальный файл.",
    "size": "Фрагмент превышает 100 МБ. Выберите более короткий диапазон или загрузите файл.",
    "timeout": "YouTube не ответил вовремя. Попробуйте более короткий фрагмент или локальный файл.",
    "network": "YouTube недоступен с сервера (сетевая ошибка). Попробуйте позднее или загрузите файл.",
    "output": "Загрузчик не создал пригодный видеофайл. Используйте разрешённую локальную копию.",
    "unknown": "Сервер не смог получить видео с YouTube. Попробуйте другую ссылку или локальный файл.",
}

class YoutubeDownloadError(Exception):
    def __init__(self, code):
        self.code = code
        super().__init__(_MESSAGES[code])

def classify_error(stderr, stdout=""):
    """Return a category only. Never return raw signed media URLs or cookies."""
    def decode(v):
        return v.decode("utf-8", errors="replace") if isinstance(v, bytes) else str(v or "")
    text = (decode(stderr) + "\n" + decode(stdout)).lower()
    if any(x in text for x in ("sign in", "sign-in", "login required", "log in", "private video", "age-restricted", "confirm you’re not a bot", "confirm you're not a bot", "members-only")):
        return "access_required"
    if any(x in text for x in ("video is unavailable", "video unavailable", "video has been removed", "not available in your country", "this video is not available")):
        return "unavailable"
    if any(x in text for x in ("is_live", "does not pass filter", "live event", "live stream is")):
        return "live"
    if any(x in text for x in ("max-filesize", "file is larger", "too large")):
        return "size"
    if any(x in text for x in ("no supported javascript runtime", "javascript runtime", "external js", "n challenge", "signature solving")):
        return "runtime"
    if any(x in text for x in ("requested format is not available", "no video formats", "no formats found")):
        return "formats"
    if any(x in text for x in ("timed out", "timeout")):
        return "timeout"
    if any(x in text for x in ("http error", "certificate_verify_failed", "unable to download", "connection refused", "network is unreachable", "name or service not known", "temporary failure", "ssl:")):
        return "network"
    return "unknown"

def build_download_command(video_id, start, duration, destination):
    if not re.fullmatch(r"[A-Za-z0-9_-]{11}", video_id):
        raise ValueError("Invalid YouTube video ID")
    if not (math.isfinite(start) and math.isfinite(duration) and math.isfinite(start+duration) and start >= 0 and 0 < duration <= 1800):
        raise ValueError("Invalid YouTube fragment range")
    template = str(destination.parent / "youtube.%(ext)s")
    return [
        "yt-dlp", "--ignore-config", "--no-playlist", "--no-cache-dir",
        "--no-progress", "--no-mtime", "--no-simulate",
        "--js-runtimes", "node", "--socket-timeout", "15",
        "--retries", "1", "--extractor-retries", "1",
        "--max-filesize", "100M", "--match-filter", "!is_live",
        "--download-sections", f"*{start}-{start+duration}",
        "-f", "bv[height<=480]+ba/b[height<=480]",
        "--merge-output-format", "mkv",
        "--print", "after_move:filepath",
        "-o", template, "--", "https://www.youtube.com/watch?v="+video_id,
    ]

def _fail(code, returncode=None):
    logger.warning("YouTube acquisition failed: category=%s exit=%s", code, returncode)
    raise YoutubeDownloadError(code)

def download_youtube_fragment(video_id, start, duration, destination):
    destination = Path(destination).resolve()
    command = build_download_command(video_id, start, duration, destination)
    # Do not inherit LAB_TOKEN, OPENAI_API_KEY or other application secrets.
    allowed = {"PATH","LANG","LC_ALL","SSL_CERT_FILE","SSL_CERT_DIR","HTTPS_PROXY","HTTP_PROXY","ALL_PROXY","NO_PROXY","https_proxy","http_proxy","all_proxy","no_proxy","SYSTEMROOT"}
    environment = {k:v for k,v in os.environ.items() if k in allowed}
    environment["HOME"] = str(destination.parent)
    try:
        result = subprocess.run(command, check=True, timeout=TIMEOUT_SECONDS, capture_output=True, env=environment, cwd=destination.parent)
    except subprocess.TimeoutExpired:
        _fail("timeout")
    except subprocess.CalledProcessError as exc:
        _fail(classify_error(exc.stderr, exc.stdout), exc.returncode)
    except OSError:
        _fail("runtime")
    # The final filename can be MP4/WebM or MKV, depending on format and merge.
    candidates = [p for p in destination.parent.glob("youtube.*")
                  if re.fullmatch(r"youtube\.(mp4|mkv|webm|mov|avi|flv|ts|m4v)",p.name,re.I)
                  and p.is_file() and not p.is_symlink()]
    if len(candidates) != 1:
        category = classify_error(result.stderr,result.stdout)
        _fail(category if category != "unknown" else "output")
    source = candidates[0]
    size = source.stat().st_size
    if size > MAX_BYTES:
        _fail("size")
    if size == 0:
        _fail("output")
    source.replace(destination)
    return destination
