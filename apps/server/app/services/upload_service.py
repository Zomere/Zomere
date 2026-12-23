"""图片上传（接口文档 8.4）。

正式方案：后端只发预签名 URL，前端 `wx.uploadFile` 直传 COS，业务接口只带 fileUrl。
省后端带宽、避免大文件超时。

本地开发没有 COS，所以这里按配置分流：
- 配了 COS（`COS_BUCKET` 等）→ 走真实预签名（需要 cos-python-sdk 依赖）；
- 没配 → 走**本地直存**：返回一个可用的 `/static/uploads/xxx` 地址，
  前端上传逻辑保持"先拿地址再传"的形状，切换到 COS 时前端不用改。
"""
import hashlib
import os
import time
import uuid
from pathlib import Path

from app.core.config import get_settings
from app.core.errors import BizCode, BizError

settings = get_settings()

UPLOAD_DIR = Path(__file__).resolve().parents[2] / "static" / "uploads"

# 只允许图片类型，避免被当成任意文件投递管道
ALLOWED = {
    "image/jpeg": ".jpg",
    "image/jpg": ".jpg",
    "image/png": ".png",
    "image/webp": ".webp",
    "image/gif": ".gif",
}
MAX_SIZE = 10 * 1024 * 1024  # 10MB，作业拍照足够


def _cos_enabled() -> bool:
    return bool(getattr(settings, "cos_bucket", "") and getattr(settings, "cos_secret_id", ""))


def presign(filename: str, content_type: str, user_id: int, origin: str = "") -> dict:
    """返回上传地址。前端拿 uploadUrl 传文件，拿 fileUrl 提交业务接口。

    字段兼容：前端 `mock/assignments.js` 读的是蛇形 `upload_url / file_url / file_key`，
    规范字段为驼峰。两套同时下发，避免前端读不到导致上传静默失败。

    `origin` 为对外根地址（如 http://127.0.0.1:8000）。小程序 `wx.uploadFile`
    与 `<image src>` 都不接受相对路径，本地直存模式也必须返回绝对地址。
    """
    ct = (content_type or "").lower().strip()
    if ct not in ALLOWED:
        raise BizError(BizCode.BAD_PARAM, "只支持 jpg / png / webp / gif 图片")

    ext = ALLOWED[ct]
    # 文件名不可信，用随机名 + 用户目录，避免路径穿越与重名覆盖
    safe_name = f"{uuid.uuid4().hex}{ext}"
    key = f"uploads/{user_id}/{time.strftime('%Y%m')}/{safe_name}"
    base = (origin or "").rstrip("/")

    if _cos_enabled():
        # 正式环境：返回 COS 预签名 PUT 地址
        try:
            from qcloud_cos import CosConfig, CosS3Client
        except ImportError:
            raise BizError(
                BizCode.SERVER_ERROR,
                "已配置 COS 但缺少 cos-python-sdk-v5 依赖",
            )
        cfg = CosConfig(
            Region=settings.cos_region,
            SecretId=settings.cos_secret_id,
            SecretKey=settings.cos_secret_key,
            Scheme="https",
        )
        client = CosS3Client(cfg)
        upload_url = client.get_presigned_url(
            Bucket=settings.cos_bucket,
            Key=key,
            Method="PUT",
            Expired=900,
            Headers={"Content-Type": ct},
        )
        file_url = f"https://{settings.cos_bucket}.cos.{settings.cos_region}.myqcloud.com/{key}"
        return _dual(
            mode="cos",
            upload_url=upload_url,
            file_url=file_url,
            key=key,
            method="PUT",
            headers={"Content-Type": ct},
            expires_in=900,
            max_size=MAX_SIZE,
        )

    # 本地开发：直存。前端用 POST + multipart 传到 uploadUrl。
    UPLOAD_DIR.mkdir(parents=True, exist_ok=True)
    return _dual(
        mode="local",
        upload_url=f"{base}{settings.api_prefix}/upload/local?key={key}",
        file_url=f"{base}/static/{key}",
        key=key,
        method="POST",
        headers={},
        expires_in=900,
        max_size=MAX_SIZE,
    )


def _dual(*, mode: str, upload_url: str, file_url: str, key: str,
          method: str, headers: dict, expires_in: int, max_size: int) -> dict:
    """同时输出驼峰与蛇形两套字段名。

    前端既有读 `uploadUrl` 的写法，也有读 `upload_url` 的写法（assignments.js），
    返回两套比让前端改一处更稳——前端零改动是本项目的既定约束。
    """
    return {
        # 规范（驼峰）
        "mode": mode,
        "uploadUrl": upload_url,
        "fileUrl": file_url,
        "key": key,
        "method": method,
        "headers": headers,
        "expiresIn": expires_in,
        "maxSize": max_size,
        # 前端读取（蛇形）
        "upload_url": upload_url,
        "file_url": file_url,
        "file_key": "file",
    }


def save_local(key: str, data: bytes, content_type: str) -> dict:
    """本地开发用：把文件真的写到 static/uploads 下。"""
    if not key.startswith("uploads/"):
        raise BizError(BizCode.BAD_PARAM, "非法的上传路径")
    if ".." in key:
        raise BizError(BizCode.BAD_PARAM, "非法的上传路径")
    if len(data) == 0:
        raise BizError(BizCode.BAD_PARAM, "文件为空")
    if len(data) > MAX_SIZE:
        raise BizError(BizCode.BAD_PARAM, "文件超过 10MB")

    path = Path(__file__).resolve().parents[2] / "static" / key
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(data)
    return {
        "fileUrl": f"/static/{key}",
        "size": len(data),
        "sha256": hashlib.sha256(data).hexdigest()[:16],
    }