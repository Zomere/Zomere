"""统一响应包裹与业务错误码。

接口文档 §8.1：所有接口返回 {code, msg, data}。
错误码：0 成功 / 401 未登录 / 403 无权限 / 1001 EXPIRED / 1002 DUP
       1003 名册校验失败 / 1004 参数校验失败 / 5000 服务端错误
"""
from typing import Any

from fastapi.responses import JSONResponse


class BizCode:
    OK = 0
    UNAUTHORIZED = 401
    FORBIDDEN = 403
    EXPIRED = 1001
    DUP = 1002
    ROSTER_MISMATCH = 1003
    BAD_PARAM = 1004
    SERVER_ERROR = 5000


DEFAULT_MSG = {
    BizCode.OK: "ok",
    BizCode.UNAUTHORIZED: "未登录或登录已过期",
    BizCode.FORBIDDEN: "无权访问该数据",
    BizCode.EXPIRED: "已失效，不可再操作",
    BizCode.DUP: "已做过啦，请勿重复提交",
    BizCode.ROSTER_MISMATCH: "学号或姓名不在班级名册内",
    BizCode.BAD_PARAM: "参数校验失败",
    BizCode.SERVER_ERROR: "服务端错误",
}


class BizError(Exception):
    """业务异常：由全局处理器转成统一响应。"""

    def __init__(self, code: int, msg: str | None = None, http_status: int = 200):
        self.code = code
        self.msg = msg or DEFAULT_MSG.get(code, "请求失败")
        # 401/403 保持 HTTP 语义，便于前端拦截器识别
        self.http_status = http_status if code not in (BizCode.UNAUTHORIZED, BizCode.FORBIDDEN) else code
        super().__init__(self.msg)


def ok(data: Any = None, msg: str = "ok") -> dict:
    return {"code": BizCode.OK, "msg": msg, "data": _with_items_alias(data)}


# 前端 packages/*/pages/*.js 与 pages/world/world.js 统一按 d.items 取列表，
# 且多数位置写成 `Array.isArray(d) ? d : (d.items || ...)`，拿不到就静默回退本地假数据。
# 后端规范键是 list，这里在响应出口补一份同引用的 items 别名：
#   ① 前端零改动即可读到真数据；② 只加键、不改 list，规范侧不受影响；
#   ③ 与上次「双字段名兼容」同一思路，属于过渡措施。
# ★ 这是【临时兼容】，不是正解。长期正解是前端改读 list：
#   - 别名使 list 与 items 指向同一数组，序列化时整份列表传两遍
#     （实测 letters/mine 7 封：955B → 1886B，膨胀 97%）
#   - 别名挂在 ok() 上，对所有接口全局生效，会掩盖以后同类字段写错的问题
#   前端改完后，删掉本函数与 _LIST_ALIAS_KEYS 两处即可完全回退，无其它耦合。
#   相关说明见 output/前端反馈清单-20261125-第二轮.md 第三节。
_LIST_ALIAS_KEYS = ("list",)


def _with_items_alias(data: Any) -> Any:
    """当 data 是含 list 的字典时，补一个指向同一列表对象的 items 键。"""
    if not isinstance(data, dict):
        return data
    for key in _LIST_ALIAS_KEYS:
        if key in data and "items" not in data:
            data["items"] = data[key]
            break
    return data


def fail(code: int, msg: str | None = None) -> JSONResponse:
    return JSONResponse(
        status_code=code if code in (BizCode.UNAUTHORIZED, BizCode.FORBIDDEN) else 200,
        content={"code": code, "msg": msg or DEFAULT_MSG.get(code, "请求失败"), "data": None},
    )


def paginated(items: list, total: int, page: int, page_size: int) -> dict:
    """接口文档 §8.2 分页结构。"""
    return {"list": items, "total": total, "page": page, "pageSize": page_size}