---
alwaysApply: false
paths: apps/**/*.{js,ts,jsx,tsx,vue,wxml,wxss,json}
---

# 代码风格与结构约定

## 通用

- 缩进 2 空格，禁止 Tab（`.editorconfig` 已约定）。
- 命名：文件与目录用 kebab-case（`emotion-record/`），变量与函数用 camelCase，常量用 UPPER_SNAKE_CASE。
- **不要引入新依赖**而不说明理由。学生项目依赖一多，环境问题会占掉大量时间。
- 不留 `console.log` 调试代码；调试信息走统一的 logger。

## 微信小程序（`apps/miniprogram/`）

- 页面按场景分目录：`pages/{模块}/`，模块名用 CODEBUDDY.md 里的对照表（如 `pages/xuhu/`）。
- 公共组件放 `components/`，命名用 kebab-case，一个组件一个目录（`wxml` / `wxss` / `js` / `json` 四件套齐全）。
- 接口请求统一走 `utils/request.js`，**禁止在页面里散写 `wx.request`**。
- 页面数据里不要放业务配置常量，抽到 `config/` 下。
- **不要提交 `project.private.config.json`**（存的是各人本地 appid）。

## 教师端（`apps/teacher-web/`）

- 组件保持无副作用，接口调用集中在 `api/` 目录，按模块分文件。
- 权限校验不要只在前端做，后端必须再校验一次。

## 后端（`apps/server/`）

- 接口路径按模块分（`/api/xuhu/...`），不要在 URL 里出现动词。
- 数据库字段与前端状态命名保持一致，避免"同一个东西三个名字"。
- 学生心理数据属敏感信息：日志里禁止打印原始答题内容与情绪记录正文，只打 ID。

## 注释

- 只写"为什么"，不写"做了什么"（代码本身能说明做了什么）。
- 临时方案、兼容性处理、TODO 必须写明**原因**和**什么时候可以删**。
