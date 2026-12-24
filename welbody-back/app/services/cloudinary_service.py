"""
Cloudinary for training videos and pictures.

The file goes from the admin's browser straight to Cloudinary (large videos never pass
through this server). This server only:

1. signs the upload (`sign_upload`): the folder is fixed to the hospital's own folder and
   only video or picture formats are accepted, so a signature cannot be reused for
   anything else;
2. checks the signature Cloudinary returns with the upload (`verify_upload`) before the
   video or picture is attached to a course, so nobody can attach someone else's file;
3. deletes the file when its material or course is deleted.

Signatures follow Cloudinary's scheme: SHA-1 of the sorted "key=value" pairs joined with
"&", followed by the API secret. Configure with CLOUDINARY_URL
(cloudinary://<api_key>:<api_secret>@<cloud_name>).
"""
import hashlib
import hmac
import json
import time
import urllib.parse
import urllib.request
from dataclasses import dataclass
from typing import Optional

from app.core.config import settings
from app.core.logging import get_logger

log = get_logger(__name__)

FORMATS = {
    "video": "mp4,mov,webm,m4v,3gp",
    "audio": "mp3,m4a,aac,wav,ogg,opus",
    "image": "jpg,jpeg,png,webp",
}
# Cloudinary keeps audio with video ("video" resource type).
RESOURCE = {"video": "video", "audio": "video", "image": "image"}
UPLOAD_WINDOW_SECONDS = 3600  # Cloudinary also refuses signatures older than an hour


@dataclass(frozen=True)
class Account:
    cloud_name: str
    api_key: str
    api_secret: str


def account() -> Optional[Account]:
    url = settings.CLOUDINARY_URL
    if not url:
        return None
    parsed = urllib.parse.urlparse(url)
    if parsed.scheme != "cloudinary" or not (parsed.username and parsed.password and parsed.hostname):
        log.warning("CLOUDINARY_URL is not in the form cloudinary://<api_key>:<api_secret>@<cloud_name>")
        return None
    return Account(cloud_name=parsed.hostname, api_key=urllib.parse.unquote(parsed.username),
                   api_secret=urllib.parse.unquote(parsed.password))


def enabled() -> bool:
    return account() is not None


def _sign(params: dict, secret: str) -> str:
    payload = "&".join(f"{k}={params[k]}" for k in sorted(params) if params[k] not in (None, ""))
    return hashlib.sha1((payload + secret).encode()).hexdigest()


def folder_for(hospital_id: str, area: str = "training") -> str:
    return f"{settings.CLOUDINARY_FOLDER}/{hospital_id}/{area}"


def sign_upload(hospital_id: str, kind: str) -> dict:
    """What the browser sends to Cloudinary with the file (kind: video, audio or image)."""
    acc = account()
    if acc is None:
        raise RuntimeError("Cloudinary is not configured")
    params = {"folder": folder_for(hospital_id), "timestamp": int(time.time()),
              "allowed_formats": FORMATS[kind]}
    resource_type = RESOURCE[kind]
    return {
        "upload_url": f"https://api.cloudinary.com/v1_1/{acc.cloud_name}/{resource_type}/upload",
        "cloud_name": acc.cloud_name, "api_key": acc.api_key, "resource_type": resource_type,
        "signature": _sign(params, acc.api_secret), **params,
    }


def verify_upload(hospital_id: str, public_id: str, version, signature: str) -> bool:
    """True when Cloudinary really returned this upload, in this hospital's folder."""
    acc = account()
    if acc is None or not public_id or not signature or version in (None, ""):
        return False
    expected = _sign({"public_id": public_id, "version": str(version)}, acc.api_secret)
    return hmac.compare_digest(expected, str(signature)) and public_id.startswith(folder_for(hospital_id) + "/")


def delivery_urls(resource_type: str, public_id: str, version, fmt: Optional[str]) -> dict:
    """Links for showing the file: automatic format and quality, plus a small copy for slow connections."""
    acc = account()
    if acc is None:
        return {}
    if resource_type == "audio":
        base = f"https://res.cloudinary.com/{acc.cloud_name}/video/upload"
        path = f"v{version}/{public_id}"
        return {"url": f"{base}/q_auto/{path}.mp3", "url_low": f"{base}/br_64k/{path}.mp3", "poster": None}
    base = f"https://res.cloudinary.com/{acc.cloud_name}/{resource_type}/upload"
    path = f"v{version}/{public_id}"
    if resource_type == "video":
        return {
            "url": f"{base}/q_auto,vc_auto,w_1280,c_limit/{path}.mp4",
            "url_low": f"{base}/q_auto:low,vc_auto,w_480,c_limit/{path}.mp4",
            "poster": f"{base}/so_1,w_640,c_limit,q_auto/{path}.jpg",
        }
    return {
        "url": f"{base}/f_auto,q_auto,w_1600,c_limit/{path}",
        "url_low": f"{base}/f_auto,q_auto:low,w_640,c_limit/{path}",
        "poster": f"{base}/f_auto,q_auto,w_480,c_limit/{path}",
    }


def delete(resource_type: Optional[str], public_id: Optional[str]) -> None:
    """Remove a file from Cloudinary. Failures are logged, never raised."""
    acc = account()
    if acc is None or not public_id or resource_type not in FORMATS:
        return
    resource_type = RESOURCE[resource_type]
    params = {"public_id": public_id, "timestamp": int(time.time()), "invalidate": "true"}
    body = urllib.parse.urlencode({**params, "api_key": acc.api_key,
                                   "signature": _sign(params, acc.api_secret)}).encode()
    url = f"https://api.cloudinary.com/v1_1/{acc.cloud_name}/{resource_type}/destroy"
    try:
        with urllib.request.urlopen(urllib.request.Request(url, data=body, method="POST"), timeout=10) as r:  # noqa: S310
            result = json.loads(r.read() or b"{}").get("result")
            if result not in ("ok", "not found"):
                log.warning("cloudinary_delete_unexpected", extra={"public_id": public_id, "result": result})
    except Exception as exc:  # network trouble must not stop deleting the record
        log.warning("cloudinary_delete_failed", extra={"public_id": public_id, "error": str(exc)})
