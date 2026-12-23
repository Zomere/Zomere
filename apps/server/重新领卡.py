# -*- coding: utf-8 -*-
"""清空节气卡领取记录，让升级高清版后可以重新领卡、重新渲染。

用法（在 apps/server 目录下）：
    D:\\python\\python.exe 重新领卡.py

执行后重启 uvicorn，再进小程序领一次节气卡即可看到高清新版卡面。
只删 term_cards / term_claims 两张表的数据，不影响其他任何数据。
"""
import sys

from app.core.database import SessionLocal
from app.models import TermCard, TermClaim


def main() -> None:
    db = SessionLocal()
    try:
        n1 = db.query(TermCard).delete()
        n2 = db.query(TermClaim).delete()
        db.commit()
        print(f"已清除节气卡记录：term_cards {n1} 条、term_claims {n2} 条。")
        print("现在请重启后端（Ctrl+C 后重新 uvicorn），再进小程序重新领卡。")
    except Exception as e:  # noqa: BLE001
        db.rollback()
        print("清理失败：", e)
        sys.exit(1)
    finally:
        db.close()


if __name__ == "__main__":
    main()
