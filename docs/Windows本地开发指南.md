# Windows 本地开发指南

## 1. 适用范围

本指南覆盖本地开发、测试、迁移、容器启动和健康检查；路线图第一至第四阶段已实现。正式多租户/RBAC、GPU/ComfyUI、媒体生成和计费仍不在当前范围。

## 2. 工具版本

| 工具 | 锁定版本 | 用途 |
| --- | --- | --- |
| Node.js | 24.22.3（最低 24） | 前端构建 |
| pnpm | 11.25.0 | 前端依赖与锁文件 |
| Python | 3.12.10 | 后端运行与迁移；满足 `>=3.12,<3.13` |
| uv | 0.13.10 | 后端依赖与锁文件 |
| Docker Desktop | 4.100.1（开发工具） | Compose 容器运行 |
| Git | 2.56.1 | 源码同步 |
| WSL | 3.0.5，内核 6.18.58.1 | Docker Linux 容器后端 |

Docker Desktop 仅作为开发工具，不作为生产运行时组件。正式容器运行时使用 Compose 中声明的 PostgreSQL、Valkey、Python 和 Nginx 镜像。

当前验证机不使用 Codex 隐藏缓存路径。用户级可复现路径为：

| 命令 | 可执行文件 |
| --- | --- |
| `node` | `D:\Tools\node\node-v24.22.3-win-x64\node.exe` |
| `pnpm` | `D:\Tools\pnpm\pnpm.exe` |
| `python` | `D:\Tools\Python312\python.exe` |
| `uv` | `D:\Tools\uv\uv.exe` |
| `git` | `D:\Tools\Git\cmd\git.exe` |
| `docker` | `D:\Docker\resources\bin\docker.exe` |

这些目录已写入用户级 `Path`。后端 `.venv` 使用 `D:\Tools\Python312\python.exe` 创建。

当前验证机的 Docker Desktop 程序安装于 `D:\Docker`，WSL 数据根目录配置为 `D:\DockerData`。安装时使用官方参数：

```powershell
Start-Process 'Docker Desktop Installer.exe' -Wait -ArgumentList @(
  'install',
  '--quiet',
  '--accept-license',
  '--backend=wsl-2',
  '--installation-dir=D:\Docker',
  '--wsl-default-data-root=D:\DockerData'
)
```

`C:\Program Files\Docker\cli-plugins` 是 Docker Desktop 保留的 CLI 插件目录，不属于主程序目录。不要手工剪切该目录，以免 Docker CLI 插件失效。

## 3. 准备环境

### 3.1 前端

在 `frontend/` 目录执行：

```powershell
pnpm install --frozen-lockfile
```

### 3.2 后端

在 `backend/` 目录执行：

```powershell
uv sync --frozen --dev
```

### 3.3 环境变量

复制根目录模板：

```powershell
Copy-Item .env.example .env
```

`.env` 已在 `.gitignore` 中排除。示例密码只能用于本地开发，不得用于共享或生产环境。API 响应不会返回数据库连接串或缓存连接串。

## 4. 一键启动

在仓库根目录执行：

```powershell
docker compose up --build
```

启动后访问：

- 前端：`http://127.0.0.1:8080`
- 后端 OpenAPI：`http://127.0.0.1:8000/api/docs`
- 存活检查：`http://127.0.0.1:8000/api/v1/health/live`
- 依赖就绪检查：`http://127.0.0.1:8000/api/v1/health/ready`

PostgreSQL 和缓存端口只绑定到本机回环地址。数据库和缓存均有持久化卷。

## 5. 本地非容器开发

前端：

```powershell
Set-Location frontend
pnpm dev
```

后端：

```powershell
Set-Location backend
uv run alembic upgrade head
uv run uvicorn app.main:app --reload --port 8000

# 独立终端
Set-Location backend
uv run python -m app.production_worker
```

Vite 开发服务器会把 `/api` 代理到 `http://127.0.0.1:8000`。如 PostgreSQL 或缓存未启动，API 存活检查仍应成功，依赖就绪检查会返回 `503` 和 `degraded`。

## 6. 测试

前端：

```powershell
pnpm lint
pnpm typecheck
pnpm test
pnpm build
```

后端：

```powershell
uv run ruff check .
uv run ruff format --check .
uv run pytest -q
```

后端测试必须使用独立 PostgreSQL 数据库，不能把 `TEST_DATABASE_URL` 指向开发库。推荐一次性创建：

```powershell
Set-Location ..
docker compose exec postgres createdb -U ai_shortdrama ai_shortdrama_test
Set-Location backend
$env:TEST_DATABASE_URL="postgresql+asyncpg://ai_shortdrama:change-me-for-local-development@127.0.0.1:5432/ai_shortdrama_test"
$env:TEST_REDIS_URL="redis://127.0.0.1:6379/15"
uv run pytest -q
```

`conftest.py` 会在 collection 前执行以下保护：

- 拒绝 `TEST_DATABASE_URL` 与 `DATABASE_URL` 指向同名数据库；
- 拒绝数据库名不包含 `_test` 的测试库；
- 连接后校验 `current_database()`；
- 自动在测试库执行 Alembic `upgrade head`；
- 清空测试进程中的模型名、API Key 和 Provider 备用密钥；
- session 开始和结束均取消遗留 Run/Approval/Tool/Step、撤销 lease、关闭 Session 并软删除测试项目。

因此不需要停止真实 `agent-worker` 或 `production-worker`。测试只访问名称包含 `_test` 的数据库，未配置测试 URL 时 pytest 会直接拒绝，而不是回退到开发库。

## 7. 数据库迁移

```powershell
uv run alembic upgrade head
uv run alembic downgrade base
uv run alembic upgrade head
```

## 8. 停止与排障

常规停止：

```powershell
docker compose down
```

不要使用 `docker compose down -v` 清除开发数据，除非已确认卷内数据无需保留。

如果 Docker 引擎状态为 `stopped`，先执行：

```powershell
docker desktop status
docker desktop start
```

Windows 10 首次安装 WSL2/Virtual Machine Platform 后通常需要重启。重启前不得声称 Docker 或依赖容器已验证通过。

## 9. 安全边界

- 不提交真实 `.env`、Token、密钥或生产连接串。
- 后端不向浏览器返回数据库/缓存密码或内部主机名。
- 缓存仅用于短期加速，不能成为任务或业务状态唯一事实源。
- 当前页面仅展示技术健康状态，不代表租户、Agent 或 GPU 业务已完成。
