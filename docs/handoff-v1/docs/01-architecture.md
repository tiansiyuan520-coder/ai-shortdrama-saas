# 总体架构

## 技术基线（需ADR确认）
Web：Vue3 + TypeScript + Vite；Canvas：Vue Flow（先审计 Toonflow 实现与补丁）；状态：Pinia。
Backend：Python + FastAPI + Pydantic；DB：PostgreSQL；Redis用于缓存/限流/协调。
Worker：从 Celery/Dramatiq/Arq 中基准测试选择；Storage：S3兼容对象存储；媒体：FFmpeg独立Worker。
可观测性：OpenTelemetry、结构化日志、指标和告警。V1建议模块化单体+独立Worker，不早期微服务化。

## 模块边界
identity、tenant、projects、story、assets、storyboard、canvas、agent、tasks、providers、comfyui、billing、storage、admin。

## 部署
无状态 API/Web；Postgres持久化；Redis不作为任务唯一事实源；任务队列可重复投递，Worker必须幂等；
按 agent/image/video/comfyui/media 分队列；GPU由第三方实例承载；密钥使用KMS/Secret Manager或等效服务。

## 原则
业务数据库为事实源；缓存/画布不是事实源；所有异步任务可恢复；Provider失败不破坏业务数据；
租户边界在 Use Case/Repository 强制校验，必要时叠加 PostgreSQL RLS。
