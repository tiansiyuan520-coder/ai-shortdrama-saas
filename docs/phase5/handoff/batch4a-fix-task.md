# 第五阶段第四批 A 阻塞问题修复

## 1. 背景

第四批 A 主体实现、迁移、前端和浏览器流程已经通过。

评审发现两个会破坏版本语义的核心问题：

1. AssetVersion 和 VariantVersion 的 content_digest 在媒体绑定写入前计算；后续继续向版本插入或删除媒体，不会改变摘要。
2. AssetVariantVersion 没有记录来源 AssetVersion，只保存稳定 asset_id，无法判断造型基于哪个角色外观版本。

另有一个媒体生命周期保护和 Variant 媒体操作缺口需要一起修复。

## 2. 边界

- 工作区：`D:\AI短剧平台`
- 分支：`phase5/production-foundation`
- 当前 head：`20261130_0012`
- 保留全部未提交修改。
- 不进入第四批 B 或第五批。
- 不 commit、push、PR 或合并。

## 3. 修复 1：版本摘要必须覆盖完整媒体快照

当前问题：

- `create_asset_version` 先计算 digest，再复制/修改媒体。
- `_attach_reference_media`、`add_media_binding` 和 `remove_media_binding` 在版本已生成后继续变更媒体绑定。
- 结果是相同 AssetVersion 的媒体内容发生变化，但 content_digest 不变。

必须修正：

1. AssetVersion 的 content_digest 必须覆盖：
   - 核心字段；
   - 类型详情；
   - 完整媒体绑定集合；
   - 每个媒体的 ID、role、ordinal 和 SHA-256。
2. 先构造目标媒体集合，再计算摘要。
3. 计算摘要后再一次性插入版本、详情和全部媒体绑定。
4. 不允许版本插入后继续增删该版本的媒体绑定。
5. `add_media_binding`：
   - 以当前版本媒体集合为基线；
   - 加入目标绑定；
   - 创建并激活一个新版本；
   - 新版本摘要必须不同于旧版本。
6. `remove_media_binding`：
   - 以当前版本媒体集合为基线；
   - 删除目标绑定；
   - 创建并激活一个新版本；
   - 新版本摘要必须不同于旧版本。
7. 旧 PATCH 的 reference_media_id 也必须在创建版本前进入目标媒体集合，不得版本创建后再补绑定。
8. 历史版本媒体保持不变。
9. `create_initial_asset_version` 同样先包含媒体再计算摘要。
10. VariantVersion 也要按同样规则覆盖其媒体快照。

新增测试：

- 同一核心字段、不同媒体集合的 AssetVersion digest 不同。
- 同一核心字段、不同媒体 order/role 的 digest 不同。
- add media 后新版本 digest 变化。
- remove media 后新版本 digest 变化。
- 历史版本 digest 和媒体绑定不变。
- 重复媒体绑定失败时不留下新版本。
- 旧 PATCH reference_media 路径 digest 正确。

## 4. 修复 2：VariantVersion 必须记录来源 AssetVersion

新增迁移建议：

- `20261130_0013_asset_version_basis_hardening.py`

给 `asset_variant_versions` 增加：

- source_asset_version_id，非空

要求：

1. source AssetVersion 必须属于同一个 asset_id、organization_id、project_id。
2. 使用复合外键约束，不能只靠应用层。
3. AssetVariantVersion content_digest 包含 source_asset_version_id 和源版本 content_digest。
4. basis_digest 包含：
   - asset_id；
   - variant_id；
   - variant_type；
   - source_asset_version_id；
   - source AssetVersion content_digest。
5. create VariantVersion 时：
   - 若请求提供 source_asset_version_id，校验必须同 asset；
   - 未提供时使用 Asset 当前版本；
   - 当前版本为空时返回 409。
6. API Read 返回 source_asset_version_id。
7. UI 显示来源 AssetVersion。
8. 已有 VariantVersion 回填：
   - source_asset_version_id 使用所属 Asset 当前版本；
   - 若不存在可用 current，迁移必须失败并报告，不得伪造。
9. 迁移 downgrade 可移除字段和约束，但不删除业务行。

## 5. 修复 3：VariantVersion 媒体必须可操作

新增 API：

- GET `/api/v1/asset-variant-versions/{version_id}/media?project_id=`
- POST `/api/v1/asset-variant-versions/{version_id}/media?project_id=`
- DELETE `/api/v1/asset-variant-versions/{version_id}/media/{binding_id}?project_id=`

要求：

1. 只允许当前 VariantVersion 增删媒体。
2. 历史 VariantVersion 写操作返回 409 ASSET_VERSION_IMMUTABLE。
3. add/remove 必须创建并激活新 VariantVersion，快照规则与 AssetVersion 一致。
4. 新 VariantVersion 的 attributes、source version 和媒体集合全部包含在 digest 中。
5. 媒体必须属于同项目。
6. API Read 返回 VariantVersion media bindings。
7. AssetDetailPage 增加 VariantVersion 参考媒体显示和增删操作。
8. 浏览器测试至少上传一张真实图片并绑定到一个 COSTUME VariantVersion。
9. 刷新和服务重启后仍能读取。

## 6. 修复 4：被版本引用的媒体不得静默删除

当前 Media 删除会 soft delete MediaAsset，并删除旧 AssetMediaLink/EpisodeMediaLink，但没有检查新 AssetMediaBinding。

必须：

1. 删除媒体前检查是否存在任何 AssetMediaBinding。
2. 存在版本引用时返回：

```text
409 MEDIA_IN_USE
```

3. 不得先删除媒体再让历史版本引用悬空。
4. 当前版本 detach 后，如果历史版本仍引用，媒体仍不可删除；这符合历史保留要求。
5. 项目整体删除仍保留媒体引用审计，不物理删除。
6. 测试覆盖：
   - 绑定到 AssetVersion 后删除媒体返回 409。
   - 从当前 AssetVersion detach 后历史仍引用，删除仍 409。
   - 不与任何资产版本关联的媒体可正常删除。

## 7. 修复 5：版本记录不可变审计

检查所有 AssetVersion / VariantVersion 详情和媒体写路径：

- 不存在创建后再 UPDATE 版本行的正文、详情或摘要。
- 不存在向已存在版本追加媒体。
- 不存在从已存在版本删除媒体。
- 所有变更都创建新版本。
- 历史版本写操作 409。

## 8. 迁移与兼容

新增 0013 迁移：

- 增加 Variant source_asset_version_id。
- 增加对应复合外键、唯一/索引。
- 回填已有 VariantVersion。
- 重新计算受影响的 VariantVersion content/basis digest。
- 可选：重新计算现有 AssetVersion digest 以纳入 media snapshot；如果算法变化，必须明确执行数据迁移，不允许新旧版本摘要算法混用。

要求：

- `upgrade -> downgrade -> upgrade`。
- 旧业务数据与第三批数据不变。
- Alembic check 无新操作。
- 开发库执行前使用可恢复备份。

## 9. 测试

- 全量后端测试。
- 新增 digest/media/variant/source/delete-in-use 测试。
- 前端 lint/typecheck/test/build。
- 三档浏览器验收，完成后关闭 Chrome/Playwright、临时 Vite 和后端，检查 5174/8001 无监听。
- Compose 五服务保持正常。

## 10. 文档

更新：

- 第四批 A 执行报告
- API 接口规范
- 数据库设计
- 第五阶段数据模型
- 开发进度
- 工作日志
- 第五阶段进度追踪

新增证据：

- `docs/verification/phase5-batch4a-revalidation/`

## 11. 完成边界

修复完成后停止。

不得进入第四批 B。

不得 commit、push、PR 或合并 main。
