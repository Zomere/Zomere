"""PyCharm 直跑入口：在项目树右键本文件 → Run 即可启动后端。

等价于命令行 uvicorn app.main:app --host 0.0.0.0 --port 8000。
不要直接右键 app/main.py 运行：脚本模式下 sys.path 只含 app/ 目录，
会报 No module named 'app'；本文件位于 apps/server 根目录，故可正确导入。
"""
import os

# .env 按工作目录相对读取，这里强制落到 apps/server，保证任何工作目录启动都一致
os.chdir(os.path.dirname(os.path.abspath(__file__)))

import uvicorn

if __name__ == "__main__":
    uvicorn.run("app.main:app", host="0.0.0.0", port=8000)