# 第五阶段第九批：导出、硬化与封板

## 1. 边界

第八批已通过独立复核。本批完成版本化项目导出包、完整性清单、最终性能/安全/浏览器/迁移/恢复门禁和第五阶段封板文档。

基线：分支 `phase5/production-foundation`，HEAD `31ebeb3`，Alembic `20261130_0020`，后端 `79 passed`，前端 27 tests / 174 modules，OpenAPI 216/327。

完整保留全部未提交修改。本批完成前不 commit、push、PR、合并。不得进入真实媒体生成、GPU、计费或第十阶段 UI 改版。

## 2. Export 数据模型

新增稳定/版本化导出结构：

- `production_exports`
- `production_export_versions`
- `production_export_items`

要求：

- 稳定 Export 归属 Project，保存 current_version_id、revision、status。
- ExportVersion 不可变，保存 manifest schema/app/schema version、export digest、basis digest、ZIP media ID、创建人和时间。
- ExportItem 保存相对路径、source type/id/version、media ID、SHA-256、MIME、size、ordinal。
- 所有来源必须同项目、真实存在并符合目标类型；跨项目或缺失来源拒绝。
- 导出只包含当前已选版本快照，不复制可变 current 指针作为唯一依据。
- 不在 JSON manifest 中藏关键关系；数据库表是事实源。
- 同一项目重复导出可由幂等键复用或明确创建新版本，规则一致并测试。

## 3. ZIP 与 Manifest

- 使用 Python 标准库生成真实 ZIP，通过现有 MediaStoragePort 持久化，不保存临时本地绝对路径。
- Manifest 使用规范 JSON，包含 schema version、项目/Export/Version、生成时间、文件相对路径、SHA-256、MIME、size 和 basis。
- ZIP 中不得包含 `.env`、密钥、内部绝对路径、数据库连接串或临时文件。
- 生成后重新读取 ZIP，逐项校验 CRC/hash、条目数、重复路径和路径穿越。
- 提供 manifest 下载和 ZIP content 读取。
- 删除被 Export 引用的媒体必须 `409 MEDIA_IN_USE`。
- 导出为确定性可验证文件；不得用预置 ZIP、固定摘要或 Mock 冒充。

## 4. API 与前端

项目级 API：

- Export 列表/创建/读取。
- Version 历史/current activation。
- Manifest JSON 下载。
- Package ZIP 下载。
- 完整性验证结果。

项目级前端页面或现有工作台入口：

- 创建导出、选择真实范围/版本、显示 manifest 项和大小。
- 显示 project scope、version、digest、文件数、验证状态。
- 下载 manifest/ZIP，错误/空/加载状态完整。
- 不展示媒体生成、GPU 或计费假能力。

## 5. 硬化要求

- 全项目/Export 作用域与 RLS 边界说明。
- 路径穿越、ZIP bomb 风险、重复路径、超大文件/总大小限制。
- Manifest schema 与 JSON 解析上限。
- 防止将内部对象 key、密码、Token、真实 Provider 密钥写入 ZIP/日志/报告。
- API 下载头正确、Content-Type/SHA 头一致。
- 项目软删除后 Export 入口 404。
- 性能门禁：真实 1,000 项导出或等价上限，记录耗时、内存/大小、ZIP 项数和 hash 校验。
- 并发导出/版本激活一致且幂等。

## 6. 最终测试

- 后端全仓 Ruff/format 与真实 PostgreSQL/Valkey 全量 pytest。
- 前端 lint/typecheck/test/build。
- 全部迁移 `upgrade -> downgrade -> upgrade`，开发库升级前备份并比较数据。
- OpenAPI、Compose 六服务健康、Agent Worker、production-worker、SSE。
- 真实 Chrome 三档 1440x900、768x1024、390x844，创建导出、下载 manifest/ZIP、验证内容与刷新。
- 浏览器结束关闭 Chrome/Playwright、临时 Vite/后端，确认 `5174/8001` 无监听。
- `git diff --check`、高置信度敏感信息扫描、Markdown/JSON 验证。

## 7. 封板交付

新增：

- `docs/第五阶段第九批导出硬化与封板执行报告.md`
- `docs/第五阶段生产引擎最终验收报告.md`
- `docs/verification/phase5-batch9/`

更新 README、开发进度、工作日志、第五阶段追踪、数据库、API、ADR、开源组件清单和最终能力/限制说明。

报告必须包含真实功能、文件、迁移、API、测试、性能、安全、浏览器、已知问题、未完成项和阶段完成结论。

## 8. Git 边界

执行台本批只完成实现和验证，不 commit/push/PR/合并。完成后停止，等待总控独立最终复核。

总控复核通过后，才允许在唯一阶段分支创建 Conventional Commit、推送一次、创建唯一第五阶段 PR，CI 全绿后普通 merge 到 `main`；禁止 force-push、squash 和删除历史分支。
