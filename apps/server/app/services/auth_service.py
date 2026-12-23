"""账号服务：注册（名册实名校验）、登录（code 换 token）、档案读写。"""
import hashlib
import secrets

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.errors import BizCode, BizError
from app.core.security import create_token
from app.models import ClassRoster, Profile, SelfEval, User

settings = get_settings()


def _mock_openid(code: str) -> str:
    digest = hashlib.sha256(f"qgz:{code}".encode()).hexdigest()
    return f"mock_{digest[:28]}"


def _wx_openid(code: str) -> str:
    """jscode2session：真实 wx.login code 换 openid。失败抛带微信 errcode 的业务错。"""
    import json
    import urllib.parse
    import urllib.request

    url = "https://api.weixin.qq.com/sns/jscode2session?" + urllib.parse.urlencode(
        {
            "appid": settings.wx_appid,
            "secret": settings.wx_secret,
            "js_code": code,
            "grant_type": "authorization_code",
        }
    )
    try:
        with urllib.request.urlopen(url, timeout=8) as resp:
            data = json.loads(resp.read().decode("utf-8"))
    except Exception as exc:  # 网络不可达等
        raise BizError(BizCode.SERVER_ERROR, f"微信登录接口请求失败：{exc}")
    openid = data.get("openid")
    if not openid:
        raise BizError(
            BizCode.UNAUTHORIZED,
            f"微信登录校验失败（errcode {data.get('errcode')}）：{data.get('errmsg')}",
        )
    return str(openid)


def _openid_from_code(code: str, fallback: str | None = None) -> str:
    """code 换 openid。

    - `register:` / `mock:` 前缀为联调/演示约定码，走派生 openid（仅 allow_mock_login 开启时）；
    - 其余 code 视为 wx.login 真实 code：配置了 appid+secret 就调 jscode2session；
    - 真实校验失败且给了 fallback、且允许 mock 时，用 fallback 派生兜底
      （开发期微信接口不可达仍能入场；生产 allow_mock_login=False 时此路不存在）。
    """
    if code.startswith("register:") or code.startswith("mock:"):
        if not settings.allow_mock_login:
            raise BizError(BizCode.SERVER_ERROR, "开发期 mock 登录已关闭")
        return _mock_openid(code)
    if settings.wx_appid and settings.wx_secret:
        try:
            return _wx_openid(code)
        except BizError:
            if fallback and settings.allow_mock_login:
                return _mock_openid(fallback)
            raise
    if not settings.allow_mock_login:
        raise BizError(BizCode.SERVER_ERROR, "开发期 mock 登录已关闭")
    return _mock_openid(code)


def check_roster(db: Session, class_id: str, student_no: str, real_name: str) -> ClassRoster:
    """名册白名单校验。不在名册内一律拒绝，防止编造学号入场。"""
    row = db.scalar(
        select(ClassRoster).where(
            ClassRoster.class_id == class_id,
            ClassRoster.student_no == student_no,
        )
    )
    if not row or row.name.strip() != real_name.strip():
        raise BizError(BizCode.ROSTER_MISMATCH)
    return row


def register(
    db: Session,
    student_no: str,
    class_id: str,
    real_name: str,
    nick: str | None,
    hero_id: str | None,
    code: str | None,
) -> tuple[User, str]:
    # 一人一号：同学号同班已注册则拒绝
    exists = db.scalar(
        select(User).where(User.student_no == student_no, User.class_id == class_id)
    )
    if exists:
        raise BizError(BizCode.DUP, "该学号已注册，请直接登录")

    check_roster(db, class_id, student_no, real_name)

    openid = _openid_from_code(
        code or f"register:{class_id}:{student_no}",
        fallback=f"register:{class_id}:{student_no}",
    )
    user = User(
        openid=openid,
        student_no=student_no,
        class_id=class_id,
        real_name=real_name,
        role="student",
        nick=nick or real_name,
        hero_id=hero_id or "m01",
    )
    db.add(user)
    db.flush()
    db.add(Profile(user_id=user.id))
    # 自评节点属隐私内容，与情绪/日记同级隔离（见 SelfEval 注释）
    db.add(SelfEval(user_id=user.id, self_eval_nodes=[]))
    db.commit()
    db.refresh(user)
    return user, create_token(user.id, user.role)


def login(
    db: Session,
    code: str,
    class_id: str | None = None,
    student_no: str | None = None,
    real_name: str | None = None,
) -> tuple[User, str]:
    """微信登录无密码体系：code 换 openid，按 openid 找账号。

    兜底逻辑：前端登录码约定为 `register:{classId}:{studentNo}`，与注册时
    未传 code 的派生规则同源，正常情况按 openid 就能直接命中。

    但存在两种历史情况会导致按 openid 查不到：
    1. 早期用其它 code 注册的账号（如测试期 mock code）；
    2. 微信真实登录接入后，同一学生换了 openid。
    因此当 code 形如 `register:A:B` 时，再按「班级+学号」回查一次，
    命中即把该账号 openid 更新为本次值，避免用户被永久挡在门外。

    真实 code 迁移绑定：mock 期注册的账号换真微信登录时 openid 必然对不上，
    若调用方同时给出 班级+学号+真实姓名 且通过名册校验，则把该账号 openid
    绑定为本次真实 openid（姓名校验防冒绑）。
    """
    openid = _openid_from_code(
        code,
        fallback=f"register:{class_id}:{student_no}" if class_id and student_no else None,
    )
    user = db.scalar(select(User).where(User.openid == openid))

    if not user and code.startswith("register:"):
        parts = code.split(":")
        if len(parts) == 3 and parts[1] and parts[2]:
            class_id, student_no = parts[1], parts[2]
            user = db.scalar(
                select(User).where(
                    User.class_id == class_id, User.student_no == student_no
                )
            )
            if user:
                # 绑定本次 openid，后续登录直接命中
                user.openid = openid
                db.commit()
                db.refresh(user)

    if not user and class_id and student_no and real_name:
        check_roster(db, class_id, student_no, real_name)
        user = db.scalar(
            select(User).where(User.class_id == class_id, User.student_no == student_no)
        )
        if user:
            user.openid = openid
            db.commit()
            db.refresh(user)

    if not user:
        raise BizError(BizCode.UNAUTHORIZED, "账号不存在，请先完成入场注册")
    if not user.active:
        raise BizError(BizCode.FORBIDDEN, "该账号已停用")
    return user, create_token(user.id, user.role)


def ensure_dev_account(
    db: Session, student_no: str, class_id: str, real_name: str
) -> User:
    """开发期快速造一个学生账号（免名册校验），供本地联调使用。

    仅在 app_env == 'dev' 时可用，正式环境不会暴露。
    """
    if settings.app_env != "dev":
        raise BizError(BizCode.FORBIDDEN, "仅开发环境可用")
    user = db.scalar(
        select(User).where(User.student_no == student_no, User.class_id == class_id)
    )
    if user:
        return user
    openid = "dev_" + secrets.token_hex(8)
    user = User(
        openid=openid,
        student_no=student_no,
        class_id=class_id,
        real_name=real_name,
        role="student",
        nick=real_name,
        hero_id="m01",
    )
    db.add(user)
    db.flush()
    db.add(Profile(user_id=user.id))
    # 自评节点属隐私内容，与情绪/日记同级隔离（见 SelfEval 注释）
    db.add(SelfEval(user_id=user.id, self_eval_nodes=[]))
    db.commit()
    db.refresh(user)
    return user