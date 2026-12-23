"""后端配置：全部从环境变量 / .env 读取，不在代码里写死任何凭据。"""
from functools import lru_cache

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=".env", env_file_encoding="utf-8", extra="ignore"
    )

    # 数据库（开发期本机 MySQL）
    db_host: str = "127.0.0.1"
    db_port: int = 3306
    db_user: str = "root"
    db_password: str = ""
    db_name: str = "qiguangzhen"
    db_charset: str = "utf8mb4"

    # 鉴权
    jwt_secret: str = "dev-only-change-me"
    jwt_algorithm: str = "HS256"
    token_expire_minutes: int = 60 * 24 * 7

    # 小程序
    wx_appid: str = ""
    wx_secret: str = ""
    # 开发期没有真实 appid 时，允许用 mock code 直接登录
    allow_mock_login: bool = True

    # 腾讯云 COS（图片直传；不配则走本地直存）
    cos_region: str = "ap-guangzhou"
    cos_bucket: str = ""
    cos_secret_id: str = ""
    cos_secret_key: str = ""

    # 服务
    app_env: str = "dev"
    api_prefix: str = "/api"
    # 对外可访问的根地址（部署时必填，如 https://api.example.com）
    # 用于拼图片/节气卡的完整 URL——小程序 wx.uploadFile 与 <image> 都不接受相对路径。
    # 留空时按请求来源自动推断（本地联调够用，部署到服务器后请显式配置）。
    public_base_url: str = ""

    @property
    def database_url(self) -> str:
        pwd = self.db_password
        return (
            f"mysql+pymysql://{self.db_user}:{pwd}"
            f"@{self.db_host}:{self.db_port}/{self.db_name}"
            f"?charset={self.db_charset}"
        )

    @property
    def server_url(self) -> str:
        """不带库名，用于首次建库。"""
        return (
            f"mysql+pymysql://{self.db_user}:{self.db_password}"
            f"@{self.db_host}:{self.db_port}/?charset={self.db_charset}"
        )


@lru_cache
def get_settings() -> Settings:
    return Settings()