import json
import math
import os
import time
from pathlib import Path
import shutil
import subprocess
import threading
from fastapi import APIRouter, Depends, File, Form, Request, UploadFile
from fastapi.responses import FileResponse, JSONResponse
from PIL import Image, ImageOps, UnidentifiedImageError
from . import auth, db
from .errors import fail, require

router = APIRouter()
VIDEO_SLOTS = threading.BoundedSemaphore(2)
# D14: simple per-user upload rate limit (process-local; adequate for the
# single-worker deployment, combined with file size caps).
_UPLOAD_HISTORY = {}
_UPLOAD_LOCK = threading.Lock()
UPLOAD_PER_MINUTE = 30
VIDEO_LIMIT = 100 * 1024 * 1024
IMAGE_LIMIT = 10 * 1024 * 1024
MULTIPART_LIMIT = VIDEO_LIMIT + 1024 * 1024
FFMPEG_LOCAL_INPUT = ("-protocol_whitelist", "file", "-format_whitelist", "mov,mp4,m4a,3gp,3g2,mj2,matroska,webm")
IMAGE_MIMES = {"JPEG": "image/jpeg", "PNG": "image/png", "WEBP": "image/webp"}
FILE_EXTENSIONS = {"image/jpeg": ".jpg", "image/png": ".png", "image/webp": ".webp", "application/pdf": ".pdf", "video/mp4": ".mp4"}
_upload_last_cleanup = 0.0


class MediaUploadLimit:
    def __init__(self, app):
        self.app = app

    async def __call__(self, scope, receive, send):
        if scope["type"] != "http" or scope["method"] != "POST" or scope["path"].rstrip("/") != "/mall-api/media":
            await self.app(scope, receive, send)
            return
        limit = str(MULTIPART_LIMIT).encode()
        for name, value in scope["headers"]:
            if name != b"content-length":
                continue
            digits = value.strip().lstrip(b"0")
            if len(digits) > len(limit) or (len(digits) == len(limit) and digits > limit):
                response = JSONResponse({"error": {"code": "FILE_SIZE", "message": "上传请求超过允许大小"}}, status_code=413)
                await response(scope, receive, send)
                return

        received = 0

        async def limited_receive():
            nonlocal received
            message = await receive()
            received += len(message.get("body", b""))
            require(received <= MULTIPART_LIMIT, "FILE_SIZE", "上传请求超过允许大小", 413)
            return message

        await self.app(scope, limited_receive, send)


def _upload_rate_ok(user_id):
    global _upload_last_cleanup
    with _UPLOAD_LOCK:
        now = time.monotonic()
        if now - _upload_last_cleanup >= 60:
            for key, stamps in list(_UPLOAD_HISTORY.items()):
                if not stamps or now - stamps[-1] >= 60:
                    del _UPLOAD_HISTORY[key]
            _upload_last_cleanup = now
        history = [stamp for stamp in _UPLOAD_HISTORY.get(user_id, []) if now - stamp < 60]
        if len(history) >= UPLOAD_PER_MINUTE:
            _UPLOAD_HISTORY[user_id] = history
            return False
        history.append(now)
        _UPLOAD_HISTORY[user_id] = history
        return True


def video_tools():
    probe = os.environ.get("FFPROBE") or shutil.which("ffprobe")
    probe = str(Path(probe).resolve()) if probe and Path(probe).is_file() else None
    encoder = os.environ.get("FFMPEG")
    if not encoder and probe:
        sibling = Path(probe).with_name("ffmpeg.exe" if os.name == "nt" else "ffmpeg")
        encoder = str(sibling) if sibling.is_file() else None
    encoder = encoder or shutil.which("ffmpeg")
    encoder = str(Path(encoder).resolve()) if encoder and Path(encoder).is_file() else None
    return probe, encoder


def probe_video(probe, path):
    result = subprocess.run([probe, "-v", "error", *FFMPEG_LOCAL_INPUT, "-show_entries", "format=duration:stream=codec_type,width,height,codec_name,pix_fmt", "-of", "json", str(path)], capture_output=True, timeout=25, check=False)
    require(result.returncode == 0, "VIDEO_INVALID", "视频格式无法解码")
    return json.loads(result.stdout)


def normalize_video(probe, encoder, path, settings, limit):
    require(VIDEO_SLOTS.acquire(blocking=False), "VIDEO_BUSY", "视频处理繁忙，请稍后重试", 503)
    converted = path.with_name(path.name + ".normalizing.mp4")
    try:
        metadata = probe_video(probe, path)
        videos = [x for x in metadata.get("streams", []) if x.get("codec_type") == "video"]
        require(len(videos) == 1 and 0 < videos[0].get("width", 0) <= 3840 and 0 < videos[0].get("height", 0) <= 2160, "VIDEO_INVALID", "视频须有单一画面且分辨率不超过3840×2160")
        duration = video_duration(probe, path, metadata)
        low, high = settings["video_min_seconds"], settings["video_max_seconds"]
        require(low <= duration <= high, "VIDEO_DURATION", f"视频时长须在{low}至{high}秒之间")
        # No -t/-fs: overlong input is rejected, never shortened to manufacture eligibility.
        command = [encoder, "-hide_banner", "-loglevel", "error", "-nostdin", "-threads", "2", "-fflags", "+genpts", *FFMPEG_LOCAL_INPUT, "-i", str(path), "-map", "0:v:0", "-map", "0:a:0?", "-map_metadata", "-1", "-map_chapters", "-1", "-vf", "scale=w='min(1920,iw)':h='min(1920,ih)':force_original_aspect_ratio=decrease:force_divisible_by=2,setsar=1", "-filter_threads", "1", "-c:v", "libx264", "-preset", "veryfast", "-crf", "23", "-pix_fmt", "yuv420p", "-r", "30", "-threads", "2", "-c:a", "aac", "-b:a", "128k", "-ac", "2", "-ar", "48000", "-movflags", "+faststart", "-f", "mp4", "-n", str(converted)]
        try:
            result = subprocess.run(command, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=90, check=False)
        except subprocess.TimeoutExpired:
            fail("VIDEO_TRANSCODE_TIMEOUT", "视频转码超时，文件未保存，请降低分辨率后重试", 422)
        require(result.returncode == 0 and converted.is_file(), "VIDEO_TRANSCODE", "视频转码失败，文件未保存", 422)
        size = converted.stat().st_size
        require(0 < size <= limit, "FILE_SIZE", "转码后视频超过允许大小，文件未保存", 413)
        output = probe_video(probe, converted)
        output_videos = [x for x in output.get("streams", []) if x.get("codec_type") == "video"]
        audio = [x for x in output.get("streams", []) if x.get("codec_type") == "audio"]
        require(len(output_videos) == 1 and output_videos[0].get("codec_name") == "h264" and output_videos[0].get("pix_fmt") == "yuv420p" and 0 < output_videos[0].get("width", 0) <= 1920 and 0 < output_videos[0].get("height", 0) <= 1920 and all(x.get("codec_name") == "aac" for x in audio), "VIDEO_OUTPUT", "视频输出格式未通过跨端兼容检查", 422)
        actual_duration = video_duration(probe, converted, output)
        require(low <= actual_duration <= high and abs(actual_duration - duration) <= 0.5, "VIDEO_DURATION", "转码后视频时长异常，文件未保存", 422)
        converted.replace(path)
        return actual_duration, size
    finally:
        converted.unlink(missing_ok=True)
        VIDEO_SLOTS.release()


def video_duration(probe, path, metadata):
    """MediaRecorder's streaming WebM omits duration; inspect a bounded video packet set."""
    try:
        duration = float(metadata.get("format", {}).get("duration", 0))
    except (TypeError, ValueError):
        duration = 0
    if math.isfinite(duration) and duration > 0:
        return duration
    packets = subprocess.run([probe, "-v", "error", *FFMPEG_LOCAL_INPUT, "-select_streams", "v:0", "-read_intervals", "%+#5001", "-show_entries", "packet=pts_time,dts_time,duration_time", "-of", "json", str(path)], capture_output=True, timeout=25, check=False)
    require(packets.returncode == 0, "VIDEO_INVALID", "无法读取视频帧时间")
    samples = json.loads(packets.stdout).get("packets", [])
    require(0 < len(samples) <= 5000, "VIDEO_FRAMES", "视频帧数过多或无可读取的视频帧")
    starts, ends = [], []
    for packet in samples:
        try:
            stamp = float(packet.get("pts_time", packet.get("dts_time", "nan")))
            length = float(packet.get("duration_time", 0))
        except (ValueError, TypeError):
            continue
        if math.isfinite(stamp) and math.isfinite(length) and length >= 0:
            starts.append(stamp)
            ends.append(stamp + length)
    require(starts and max(ends) > min(starts), "VIDEO_DURATION", "视频帧时间无效")
    return max(ends) - min(starts)


def media_root():
    root = Path(os.environ.get("MALL_MEDIA_ROOT", str(db.db_path().parent / "media"))).resolve()
    root.mkdir(parents=True, exist_ok=True)
    return root


def view_media(conn, media_id):
    row = conn.execute("SELECT * FROM media WHERE id=?", (media_id,)).fetchone()
    if not row:
        return None
    value = dict(row)
    value.pop("path", None)
    value["url"] = "/mall-api/media/" + media_id
    return value


def validate_product_media(conn, user, image_ids, video_id):
    require(isinstance(image_ids, list) and len(image_ids) <= 10 and all(isinstance(x, str) for x in image_ids), "MEDIA", "图片列表无效，最多10张")
    for media_id, kind in [(x, "image") for x in image_ids] + ([(video_id, "video")] if video_id else []):
        row = conn.execute("SELECT * FROM media WHERE id=?", (media_id,)).fetchone()
        require(row and row["kind"] == kind, "MEDIA", "媒体不存在或类型不符")
        require(user["role"] == "admin" or row["user_id"] == user["id"], "MEDIA_OWNER", "不能使用其他账户的媒体", 403)


@router.post("/media")
def upload(file: UploadFile = File(...), kind: str = Form("image"), user=Depends(auth.current_user)):
    require(kind in ("image", "video", "license"), "MEDIA_KIND", "媒体类型无效")
    if kind in ("image", "video"):
        auth.require_role(user, "merchant", "admin", "user")
    # D14: per-user upload frequency cap.
    require(_upload_rate_ok(user["id"]), "RATE_LIMIT", "上传过于频繁，请稍后再试", 429)
    limit = VIDEO_LIMIT if kind == "video" else IMAGE_LIMIT
    media_id = db.uid("m_")
    path = media_root() / media_id
    size = 0
    duration = None
    created = False
    try:
        # D02: whole handler runs in FastAPI's threadpool (sync def); file reads
        # via UploadFile are thread-safe and no longer block the event loop.
        with path.open("xb") as stream:
            created = True
            while chunk := file.file.read(1024 * 1024):
                size += len(chunk)
                require(size <= limit, "FILE_SIZE", "文件超过允许大小", 413)
                stream.write(chunk)
        require(size > 0, "FILE_EMPTY", "文件为空")
        with path.open("rb") as stream:
            magic = stream.read(32)
        if kind == "video":
            probe, encoder = video_tools()
            require(probe, "FFPROBE_UNAVAILABLE", "视频校验组件尚未配置，未接受该文件", 503)
            require(encoder, "FFMPEG_UNAVAILABLE", "视频跨端转码组件尚未配置，未接受该文件", 503)
            require((len(magic) >= 12 and magic[4:8] == b"ftyp") or magic[:4] == b"\x1aE\xdf\xa3", "VIDEO_CONTAINER", "仅支持MP4或WebM容器")
            with db.reading() as conn:
                settings = db.settings(conn)
            duration, size = normalize_video(probe, encoder, path, settings, limit)
            mime = "video/mp4"
        elif kind == "license" and magic[:5] == b"%PDF-":
            mime = "application/pdf"
        else:
            with Image.open(path) as image:
                require(image.format in IMAGE_MIMES and image.width * image.height <= 20000000, "IMAGE_INVALID", "图片须为JPEG/PNG/WebP且不超过2000万像素")
                fmt = image.format
                image.verify()
            with Image.open(path) as image:
                # D05: apply EXIF orientation before re-encoding so phone photos
                # are upright; re-encode drops metadata and trailing content.
                image = ImageOps.exif_transpose(image)
                image.load()
                # Re-encode to remove metadata and trailing/polyglot content.
                if fmt == "JPEG":
                    image.save(path, format=fmt, quality=85, optimize=True)
                else:
                    image.save(path, format=fmt, optimize=True)
            size = path.stat().st_size
            require(0 < size <= limit, "FILE_SIZE", "处理后图片超过允许大小", 413)
            mime = IMAGE_MIMES[fmt]
        with db.transaction() as conn:
            conn.execute("INSERT INTO media VALUES(?,?,?,?,?,?,?,?)", (media_id, user["id"], kind, mime, str(path), size, duration, db.now()))
            db.audit(conn, user, "media.upload", "media", media_id, {"kind": kind, "size_bytes": size})
            return {"data": view_media(conn, media_id)}
    except BaseException as exc:
        if created:
            path.unlink(missing_ok=True)
        if isinstance(exc, (UnidentifiedImageError, OSError, ValueError, subprocess.TimeoutExpired, Image.DecompressionBombError)):
            fail("MEDIA_INVALID", "文件校验失败，未保存")
        raise


@router.get("/media/{media_id}")
def download(media_id: str, request: Request):
    with db.reading() as conn:
        row = conn.execute("SELECT * FROM media WHERE id=?", (media_id,)).fetchone()
        require(row, "NOT_FOUND", "媒体不存在", 404)
        image_match = ("JSON_CONTAINS(p.images, JSON_QUOTE(?))" if db.is_mysql(conn)
                       else "EXISTS(SELECT 1 FROM json_each(p.images) WHERE value=?)")
        public = row["kind"] != "license" and conn.execute("SELECT 1 FROM products p JOIN merchants m ON m.id=p.merchant_id WHERE p.status='approved' AND m.status='approved' AND (p.video_id=? OR " + image_match + ") LIMIT 1", (media_id, media_id)).fetchone()
        if not public:
            user = auth.current_user(request)
            require(user["role"] == "admin" or row["user_id"] == user["id"], "FORBIDDEN", "该文件为私有材料", 403)
        path = Path(row["path"]).resolve()
        require(path.parent == media_root() and path.is_file(), "NOT_FOUND", "媒体文件缺失", 404)
        extension = FILE_EXTENSIONS.get(row["mime"])
        require(extension, "NOT_FOUND", "媒体格式无效", 404)
        filename = media_id + extension if row["kind"] == "license" or row["mime"] == "application/pdf" else None
        return FileResponse(path, media_type=row["mime"], filename=filename,
                            headers={"X-Content-Type-Options": "nosniff", "Cache-Control": "private, no-store" if not public else "public, max-age=600", "Content-Security-Policy": "sandbox; default-src 'none'", "Referrer-Policy": "no-referrer"})
