"""图片上传路由（接口文档 8.4）。"""
from fastapi import APIRouter, Depends, File, Query, Request, UploadFile

from app.core.config import get_settings
from app.core.errors import ok
from app.core.security import require_student
from app.models import User
from app.services import upload_service

settings = get_settings()
router = APIRouter(tags=["图片上传"])


def _origin(request: Request) -> str:
    """拼对外根地址。

    优先用配置的 `PUBLIC_BASE_URL`（部署时必填）；
    未配置时按本次请求推断，本地联调够用。
    小程序 `wx.uploadFile` 与 `<image src>` 都不接受相对路径，所以这里必须给绝对地址。
    """
    if settings.public_base_url:
        return settings.public_base_url.rstrip("/")
    return str(request.base_url).rstrip("/")


@router.post("/upload/presign", summary="取上传地址（未配 COS 时走本地直存）")
def presign(
    body: dict,
    request: Request,
    user: User = Depends(require_student),
):
    """取上传地址。

    字段兼容：前端当前只传 `{filename, scene}`，不带 `contentType`。
    缺 contentType 时按文件名后缀推断（.jpg→image/jpeg 等），推断不出才拒绝。
    `scene` 仅用于日志/分目录，不影响返回结构。

    返回值里 `uploadUrl` / `upload_url` 都是**绝对地址**：
    前端 `mock/assignments.js` 直接把它交给 `wx.uploadFile`，相对路径会失败。
    """
    filename = str(body.get("filename") or "")
    content_type = str(body.get("contentType") or "").strip()

    if not content_type:
        # 按后缀兜底推断，避免前端少传一个字段就整块上传功能不可用
        ext = ("." + filename.rsplit(".", 1)[-1].lower()) if "." in filename else ""
        content_type = {
            ".jpg": "image/jpeg",
            ".jpeg": "image/jpeg",
            ".png": "image/png",
            ".webp": "image/webp",
            ".gif": "image/gif",
        }.get(ext, "")

    origin = _origin(request)
    data = upload_service.presign(filename, content_type, user.id, origin)
    # 回显 scene，便于前端按场景区分（不参与逻辑）
    if body.get("scene"):
        data["scene"] = body.get("scene")
    return ok(data)


@router.post("/upload/local", summary="本地直存（仅开发环境，正式走 COS 直传）")
async def upload_local(
    key: str = Query(description="presign 返回的 key"),
    file: UploadFile = File(...),
    user: User = Depends(require_student),
):
    data = await file.read()
    # 只允许写到自己目录下
    if not key.startswith(f"uploads/{user.id}/"):
        from app.core.errors import BizError

        raise BizError(403, "只能上传到自己的目录")
    return ok(
        upload_service.save_local(key, data, file.content_type or "image/jpeg")
    )