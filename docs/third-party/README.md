# 第三方依赖清单

本目录保存当前工程的实际锁定依赖证据；路线图第三阶段没有新增运行时依赖，前端清单已补充工作流编辑器复核信息。

- `frontend-inventory.json`：由 pnpm 安装结果生成的 Node 依赖名称、版本、许可证和 registry 来源。
- `backend-inventory.json`：由 uv 环境生成的 Python 包名称、版本、许可证和 PyPI 来源。

这两份清单不等于完整软件物料清单（SBOM），也不覆盖 Docker 基础镜像内的操作系统包。商业发布前仍需生成 SBOM、NOTICE 并复核容器镜像。

当前直接采用结论和风险说明以 `docs/开源组件实际采用清单.md` 为准。
