# 第五阶段第七批：Task Worker 与任务工作台执行报告

- 日期：2026-11-30
- 分支：`phase5/production-foundation`
- Git HEAD：`31ebeb3c3e574795961f1a7328e02a8348c6e5b0`
- 迁移前 head：`20261130_0016`
- 迁移后 head：`20261130_0017`
- 状态：本地实现、数据迁移、自动化、Compose、真实 Chrome 验收和总控独立复核全部通过

本批完整保留第二至第六批未提交修改；未 commit、push、创建 PR、合并 `main`，也未进入第八批。

## 1. 任务目标

在既有 PostgreSQL Production Task/Attempt/Event/Dependency 和第六批 Artifact/Review 能力上，交付可真实运行的独立 production-worker、四类非媒体 Executor、依赖/blocker、项目任务 API/UI、SSE 和只读 Canvas Task 投影。

以下能力不在本批范围内：

- Agent 生产 Tool、单集纵切和第八批对象上下文。
- ZIP/Export。
- 真实图片、视频、音频、ComfyUI、GPU、FFmpeg。
- 3D、认证、RBAC、RLS、计费和全局任务中心。
- 模拟进度、Mock 执行器、预置成功状态或客户端任意命令。

## 2. 数据模型与迁移

新增 `backend/migrations/versions/20261130_0017_production_worker_blockers_checkpoints.py`：

- 新增 `production_task_blockers`：依赖类型、上游 Task、目标/版本、原因、ACTIVE/RELEASED、计算/释放时间。
- 新增 `production_task_checkpoints`：Attempt 内单调 seq、phase、state、schema version 和 SHA-256。
- `production_tasks` 补充 `output_digest`、`max_attempts`、`timeout_seconds` 和运行限制约束。
- `production_task_attempts`、`production_task_dependencies` 补充组织/项目复合唯一键，供 blocker/checkpoint 复合外键引用。
- blocker、checkpoint 使用组织/项目/Task/Attempt/Dependency 复合外键与索引。
- `workflow_nodes.ref_type` 增加服务端白名单值 `task`；Canvas 仍只保存引用、坐标、尺寸和视图配置。

开发库升级前备份：

- 文件：`.codex-local/phase5-batch7-dev-before-0017.dump`
- 大小：6,404,727 bytes

迁移回滚说明：`0017` downgrade 会删除本批新增的 Task 引用 Canvas 节点及其节点配置/边，但不会删除 Task、Attempt、Event、Dependency 或既有 Canvas 行。该行为只针对 `0017` 新增的 `ref_type='task'` 数据。

## 3. 独立 Worker

新增：

- `backend/app/application/production_worker.py`
- `backend/app/production_worker.py`
- Compose `production-worker` 独立服务

运行语义：

1. 轮询 PostgreSQL `QUEUED` Task；使用 `FOR UPDATE SKIP LOCKED` 和事务 claim。
2. 多 Worker 只能有一个成功创建当前 RUNNING Attempt 和 lease。
3. heartbeat 通过 Task 行锁校验 Task、Attempt、owner、lease 和 deadline，再推进 Attempt 心跳与 lease。
4. lease 过期由后续 Worker 标记旧 Attempt `TASK_LEASE_EXPIRED`，保留旧 Attempt 审计并创建新 Attempt。
5. 执行完成先在同一事务写入业务副作用、checkpoint 和 Event；Worker 重启后可读取 `executor_completed` checkpoint 恢复结果。
6. `SIGTERM/SIGINT` 通过停止信号结束当前 Attempt，将 Task 返回 QUEUED，不留下永久 RUNNING。
7. Task deadline 超时、最大尝试耗尽、FAILED 手动重试和 BLOCKED 人工 requeue 均在 Domain/Use Case 中校验。
8. `GENERIC` 和其他未知类型不会被 production-worker 领取；未知 Executor 明确返回 `UNKNOWN_EXECUTOR`。

## 4. 四类真实 Executor

`backend/app/application/production_executors.py` 注册：

| Task type | 真实调用 | 主要输出 |
| --- | --- | --- |
| `PROMPT_VALIDATE` | `prompts.validate_prompt_version` | Prompt 目标、引用版本/summary 和约束校验 |
| `STALE_PROPAGATE` | `version_governance.propagate_stale` | 沿真实依赖边更新 Artifact currency，幂等 stale Event |
| `ARTIFACT_RECURRENCY_CHECK` | `version_governance.recalculate_current` | 核对当前 Inputs/依赖并受控回 CURRENT |
| `GOVERNANCE_VALIDATE` | ReviewDecision + VersionLock 摘要复核 | 验证 APPROVED 审核、目标稳定对象和 content/basis digest |

Executor 输入来自持久 Task 的 target type、stable ID、version ID 和 `input_digest`；不从客户端输入任意命令、Provider 参数或密钥。业务副作用复用既有 Application Use Case。

## 5. Dependency / Blocker

- 运行时门禁支持 `FINISH_TO_START`、`INPUT_VERSION`、`APPROVAL`。
- 上游未成功时下游不能 claim，Task 保持 BLOCKED。
- 上游成功后在同一事务释放 blocker 并自动 QUEUED。
- 上游失败或取消时下游保持 BLOCKED，原因包含真实上游状态。
- blocker 重新出现时复用同一 `(task_id, dependency_id)` 行并追加 `task.blocker_reactivated`，避免唯一键冲突。
- 依赖两端必须同项目；自依赖、直接/间接环和跨项目继续拒绝。

## 6. API 与 SSE

项目级接口：

- `GET /projects/{id}/production-tasks`
- `POST /projects/{id}/production-tasks`
- `GET /production-tasks/{id}?project_id=`
- `POST /production-tasks/{id}/cancel|retry|requeue?project_id=`
- `GET /production-tasks/{id}/events|attempts|dependencies|blockers|checkpoints`
- `POST /production-tasks/{id}/dependencies`
- `POST /production-task-blockers/{id}/release`
- `GET /production-tasks/{id}/events/stream`
- `GET /workflows/{id}/production-task-projection`

SSE：

- 支持 `Last-Event-ID` 和 `after_seq` 增量游标。
- Event 按 `seq` 严格递增；断线后从最后序号继续。
- 前端连接建立后显示真实“SSE 实时”，终态后停止。
- Attempt 公共响应不返回内部 `lease_owner`；lease 到期和心跳时间只用于恢复诊断。

## 7. 前端任务工作台

新增 `/projects/:projectId/tasks` 和高级导航“制作任务”：

- 任务列表、状态/Executor/目标筛选和真实摘要。
- 详情展示 Task、Attempt、Event、checkpoint、依赖和 blocker。
- cancel/retry 使用二次确认；cancel 会说明不声称外部副作用已停止。
- FAILED 才能 retry；BLOCKED 使用人工 requeue，且存在活动 blocker 时禁用。
- 可添加上游依赖并重新计算 blocker。
- 加载、错误、空状态和无模拟进度条。
- Canvas `business.task` 节点显示 Task ref、实时状态、最近 Event 和跳转；不保存业务正文。

## 8. 自动化结果

后端：

- 全仓 Ruff/format 通过，151 files formatted。
- 真实 PostgreSQL/Valkey 全量 pytest：`74 passed in 138.59s`。
- 测试库：`ai_shortdrama_batch7_test`，模型凭据清空。
- 新增覆盖：四类真实 Executor、多 Worker claim、heartbeat、lease 恢复、Worker 停止释放、checkpoint 恢复、未知 Executor、blocker 活性/释放/重激活、取消传播、deadline timeout、最大尝试、SSE 游标、Canvas 投影和项目作用域。

前端：

- lint 通过。
- typecheck 通过。
- 9 个测试文件、27 tests 通过。
- 生产构建通过，174 modules。

接口：

- OpenAPI 215 paths / 327 operations。

迁移：

- 独立 `_test` 库完成 `0017 -> 0016 -> 0017`。
- `alembic check` 无待生成操作。
- 开发备份回放库从 `0016` 升级到 `0017`，比较 148 张既有表，行数/列摘要 mismatch 0；新增 2 表。

## 9. 真实 Chrome 验收

使用真实 Chrome + 一次性 Playwright，连接正常 Compose 服务：

1. UI 创建真实 Prompt 校验 Task。
2. 创建上游/下游 Task，在 UI 添加依赖并得到持久 blocker。
3. UI 取消 QUEUED Task，确认无后续 Attempt。
4. 创建 deadline 已过期 Task，worker 标记 FAILED；UI 二次确认 retry 后成功。
5. 使用 PostgreSQL 行锁让 Artifact 重算真实等待，观察 RUNNING、Attempt、executor_started checkpoint 和 SSE。
6. 解锁后同一任务成功并写入 executor_completed checkpoint。
7. 创建 `business.task` Canvas 节点，验证 SUCCEEDED、最近 Event、只读投影和跳转任务详情。
8. 临时项目软删除。

19 张截图覆盖运行中、阻塞、成功、取消、重试和 Canvas 投影；三档视口精确为 1440×900、768×1024、390×844。横向溢出、假进度条、console/page/error response 均为 0，截图 SHA-256 全部唯一。

浏览器清理：

- Chrome/Chromium/Edge 进程数：0。
- `5174`、`8001` 无监听。
- 未启动临时 Vite 或临时后端。
- 正常 Compose frontend/backend/postgres/redis/agent-worker/production-worker 保留运行。

证据：

- `docs/verification/phase5-batch7/browser-verification.json`
- `docs/verification/phase5-batch7/test-results.json`
- `docs/verification/phase5-batch7/migration-verification.json`
- `docs/verification/phase5-batch7/data-preservation.json`
- `docs/verification/phase5-batch7/compose-verification.json`
- `docs/verification/phase5-batch7/*.png`

## 10. 已知边界

- 本批只执行四类确定性非媒体 Task；没有模型、GPU、媒体或成本写入。
- 当前仍是开发期默认组织和应用层项目作用域，不是正式认证/RBAC/RLS。
- Task 失败后自动重试策略仅为 lease 恢复 backoff；业务执行失败需要人工 retry，避免未知副作用自动重放。
- blocker 的“release”只允许在真实依赖条件已满足后释放，不能绕过依赖强制执行。
- 全局“任务中心”继续禁用。

## 11. 完成边界

第七批完成后停止，等待总控独立复核。不得 commit、push、创建 PR、合并 `main`，不得进入第八批。
