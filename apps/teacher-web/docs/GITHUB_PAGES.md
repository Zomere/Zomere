# 迁到 GitHub Pages 托管（栖光镇教师端）

目标：拿到一个**不带任何参数**的公开链接，形如 `https://<你的用户名>.github.io/qiguang-teacher/`，任何人直接打开即可。

本项目是纯前端（Vue 3 + Vite）+ 内存 mock，没有服务端、没有数据库，天然适合静态托管。路由已用 hash 模式（`#/dashboard`），静态服务器不需要 SPA 回退，刷新不会 404。

---

## 一、已经替你改好的 3 处

| 文件 | 改动 | 原因 |
|---|---|---|
| `vite.config.ts` | 新增 `base: './'` | 打包后资源引用变成相对路径 `./assets/...`。Pages 项目站点部署在 `/<仓库名>/` 子目录下，用默认的 `/assets/` 会 404。改后同一份 `dist` 既能放根目录（现在的 workbuddy 托管），也能放子目录。 |
| `.github/workflows/deploy-pages.yml` | 新增自动发布流水线 | 推到 `main` 分支后自动 `npm ci` + `npm run build`，再把 `dist` 发布到 Pages。不用本地传文件。 |
| `.gitignore` | 新增 | 排除 `node_modules/`、`dist/`、`.env.local`，避免把依赖和本地联调配置推上去。 |

本地已验证：`npm run build` 通过；把 `dist` 放到子目录 `/qiguang-teacher/` 下用静态服务器访问，登录、侧边栏路由、F5 刷新全部正常，控制台无报错。

---

## 二、方式 A：命令行推代码（推荐）

### 1. 在 GitHub 建仓库

浏览器打开 <https://github.com/new>：

- Repository name：`qiguang-teacher`（决定访问路径，建议就用这个）
- 可见性：**Public**（免费账号的 Pages 只支持公开仓库）
- 不要勾选 Add a README / .gitignore / license（保持空仓库）

### 2. 本地初始化并推送

在 Git Bash / PowerShell 里执行（把 `<你的用户名>` 换成 GitHub 用户名）：

```bash
cd "D:/WorkBuddy/售前解决岗/栖光镇教师端/teacher-frontend"
git init -b main
git add .
git commit -m "feat: 栖光镇教师端教师工作台"
git remote add origin https://github.com/<你的用户名>/qiguang-teacher.git
git push -u origin main
```

首次 push 会弹浏览器授权，或要求输入用户名 + Personal Access Token（Settings → Developer settings → Personal access tokens → Fine-grained token，勾选该仓库的 `Contents: Read and write`）。

### 3. 打开 Pages

仓库页 → **Settings** → 左侧 **Pages**：

- **Source** 选 `GitHub Actions`（不要选 Deploy from a branch）

### 4. 等 1–3 分钟

仓库页 **Actions** 标签 → 看到 `Deploy to GitHub Pages` 跑完（绿色对勾）→ 回到 Settings → Pages，顶部会显示：

```
Your site is live at https://<你的用户名>.github.io/qiguang-teacher/
```

这个链接就是最终要的：无参数、无分享码、任何浏览器/手机直接打开。

### 5. 以后怎么更新

改完代码只要：

```bash
git add . && git commit -m "更新说明" && git push
```

Actions 会自动重新构建发布，链接不变。

---

## 三、方式 B：完全不用命令行（只上传构建产物）

适合不想装 Git、也不想把源码公开的场景。

1. 本地构建：

```bash
cd "D:/WorkBuddy/售前解决岗/栖光镇教师端/teacher-frontend"
npm run build
```

2. 建一个 **Public** 空仓库，例如 `qiguang-teacher`。

3. 在仓库里新建分支 `gh-pages`：仓库页左上角分支下拉框 → 输入 `gh-pages` → Create branch。

4. 切到 `gh-pages` 分支 → **Add file** → **Upload files** → 把 `dist` 文件夹**里面的内容**（`index.html`、`assets/`、`favicon.svg` 等）全部拖进去 → Commit。

> 注意：要传 `dist` 里的内容，不是 `dist` 这一层文件夹；`index.html` 必须在仓库根目录。

5. Settings → Pages → **Source** 选 `Deploy from a branch` → Branch 选 `gh-pages` / `/ (root)` → Save。

6. 等 1–2 分钟，链接同上：`https://<你的用户名>.github.io/qiguang-teacher/`

之后每次发版，重复“本地 build → 上传覆盖 `gh-pages` 分支内容”。

---

## 四、绑定自己的域名（可选，最干净）

1. 在 `public/` 下新建文件 `CNAME`，内容只写一行域名，例如：

```
teacher.example.com
```

（`public/` 下的文件会被原样拷到 `dist` 根目录，Actions 发布时自动带上。）

2. 域名 DNS 加一条记录：

| 类型 | 主机记录 | 记录值 |
|---|---|---|
| CNAME | teacher | `<你的用户名>.github.io` |

3. Settings → Pages → Custom domain 填入 `teacher.example.com` → Save → 等证书签发后勾选 **Enforce HTTPS**。

最终链接：`https://teacher.example.com/` —— 完全符合“印在方案材料上的干净域名”。

---

## 五、常见问题

| 现象 | 原因与处理 |
|---|---|
| 打开是白屏 / 控制台 404 找不到 `/assets/...` | `vite.config.ts` 的 `base` 没设成 `'./'`，或没有重新 build。改完必须重新构建再推。 |
| 子页面刷新 404 | 本项目用 hash 路由（`#/stats`），正常不会出现。若被改成 history 模式会出现，Pages 无法配置 SPA 回退。 |
| Settings 里找不到 Pages 或提示不可用 | 仓库是 Private。免费账号需 Public；私有仓库开 Pages 需要 GitHub Pro。 |
| Actions 里 `npm ci` 失败 | `package-lock.json` 与 `package.json` 不一致。本地跑 `npm install` 重新生成 lock 后一起提交。 |
| Actions 成功但链接仍是 404 | 首次发布有 1–3 分钟延迟；也确认 Settings → Pages 的 Source 是 GitHub Actions 而不是 Deploy from a branch。 |
| 页面能开但接口全失败 | 当前 `.env.production` 是 `VITE_USE_MOCK=true`，走内存 mock，不依赖后端。若改成了真实后端，需确认后端已开启该域名的 CORS。 |
| 国内访问慢 | GitHub Pages 在国内速度不稳定，属网络问题。对外正式演示更建议公司自有服务器 / 腾讯云 EdgeOne / 阿里云 OSS 静态托管。 |

---

## 六、和现有 workbuddy 链接的关系

两套站点互不影响，可以并存：

| 站点 | 链接 | 特点 |
|---|---|---|
| workbuddy 托管（现用） | `https://qiguang-teacher.app.workbuddy.host/?sharecode=UIQVT34KT3` | 平台强制分享码，链接必须带参数；国内访问速度好 |
| GitHub Pages（新） | `https://<你的用户名>.github.io/qiguang-teacher/` | 无参数、任意打开；源码公开；国内速度一般 |

数据都是前端内存 mock，两边内容一致，登录账号 `teacher` / `admin` / `tech`，密码 `demo123`。
