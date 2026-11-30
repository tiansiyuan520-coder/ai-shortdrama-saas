from functools import cached_property
from typing import Literal

from pydantic import Field, SecretStr
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=("../.env", ".env"),
        env_file_encoding="utf-8",
        case_sensitive=False,
        extra="ignore",
        populate_by_name=True,
    )

    app_name: str = "AI Short Drama SaaS"
    app_version: str = "0.1.0"
    environment: Literal["development", "test", "production"] = Field(
        default="development", validation_alias="APP_ENV"
    )
    log_level: str = Field(default="INFO", validation_alias="APP_LOG_LEVEL")
    api_v1_prefix: str = "/api/v1"
    cors_origins: str = Field(
        default="http://localhost:5173,http://localhost:8080",
        validation_alias="API_CORS_ORIGINS",
    )

    database_url: str = Field(
        default=(
            "postgresql+asyncpg://ai_shortdrama:change-me-for-local-development"
            "@localhost:5432/ai_shortdrama"
        ),
        validation_alias="DATABASE_URL",
    )
    database_pool_size: int = Field(default=5, ge=1, le=50)
    database_pool_timeout_seconds: float = Field(default=5.0, gt=0, le=60)
    test_database_url: str = Field(default="", validation_alias="TEST_DATABASE_URL")

    redis_url: str = Field(default="redis://localhost:6379/0", validation_alias="REDIS_URL")
    test_redis_url: str = Field(default="", validation_alias="TEST_REDIS_URL")
    redis_connect_timeout_seconds: float = Field(default=2.0, gt=0, le=30)
    media_root: str = Field(default="./data/media", validation_alias="MEDIA_ROOT")
    media_max_upload_bytes: int = Field(default=50 * 1024 * 1024, ge=1024, le=1024 * 1024 * 1024)
    media_provider: str = Field(default="", validation_alias="MEDIA_PROVIDER")
    media_default_image_model_key: str = Field(
        default="doubao-seedream-5.0-flash",
        validation_alias="MEDIA_DEFAULT_IMAGE_MODEL_KEY",
    )
    media_provider_timeout_seconds: float = Field(
        default=60.0,
        gt=0,
        le=300,
        validation_alias="MEDIA_PROVIDER_TIMEOUT_SECONDS",
    )
    media_provider_poll_seconds: float = Field(
        default=0.5,
        gt=0,
        le=10,
        validation_alias="MEDIA_PROVIDER_POLL_SECONDS",
    )
    media_max_active_jobs_per_project: int = Field(
        default=2,
        ge=1,
        le=20,
        validation_alias="MEDIA_MAX_ACTIVE_JOBS_PER_PROJECT",
    )
    media_daily_jobs_per_project: int = Field(
        default=50,
        ge=1,
        le=10_000,
        validation_alias="MEDIA_DAILY_JOB_LIMIT_PER_PROJECT",
    )
    enable_dev_simulated_video: bool = Field(
        default=False,
        validation_alias="ENABLE_DEV_SIMULATED_VIDEO",
    )
    simulated_video_delay_ms: int = Field(
        default=0,
        ge=0,
        le=60_000,
        validation_alias="SIMULATED_VIDEO_DELAY_MS",
    )
    simulated_video_task_timeout_seconds: int = Field(
        default=60,
        ge=1,
        le=300,
        validation_alias="SIMULATED_VIDEO_TASK_TIMEOUT_SECONDS",
    )
    ark_api_base_url: str = Field(
        default="https://ark.cn-beijing.volces.com/api/v3",
        validation_alias="ARK_API_BASE_URL",
    )
    ark_api_key: SecretStr = Field(default=SecretStr(""), validation_alias="ARK_API_KEY")
    ark_image_model: str = Field(default="", validation_alias="ARK_IMAGE_MODEL")
    ark_image_timeout_seconds: float = Field(
        default=60.0,
        gt=0,
        le=300,
        validation_alias="ARK_IMAGE_TIMEOUT_SECONDS",
    )
    ark_image_download_timeout_seconds: float = Field(
        default=30.0,
        gt=0,
        le=120,
        validation_alias="ARK_IMAGE_DOWNLOAD_TIMEOUT_SECONDS",
    )
    ark_image_max_output_bytes: int = Field(
        default=50 * 1024 * 1024,
        ge=1024,
        le=512 * 1024 * 1024,
        validation_alias="ARK_IMAGE_MAX_OUTPUT_BYTES",
    )
    ark_image_max_width: int = Field(
        default=2880,
        ge=1280,
        le=6000,
        validation_alias="ARK_IMAGE_MAX_WIDTH",
    )
    ark_image_max_height: int = Field(
        default=2880,
        ge=1280,
        le=6000,
        validation_alias="ARK_IMAGE_MAX_HEIGHT",
    )
    ark_image_max_redirects: int = Field(
        default=3,
        ge=0,
        le=5,
        validation_alias="ARK_IMAGE_MAX_REDIRECTS",
    )
    ark_image_watermark: bool = Field(
        default=False,
        validation_alias="ARK_IMAGE_WATERMARK",
    )
    dashscope_api_base_url: str = Field(
        default="",
        validation_alias="DASHSCOPE_API_BASE_URL",
    )
    dashscope_api_key: SecretStr = Field(
        default=SecretStr(""),
        validation_alias="DASHSCOPE_API_KEY",
    )
    bfl_api_base_url: str = Field(
        default="https://api.bfl.ai/v1",
        validation_alias="BFL_API_BASE_URL",
    )
    bfl_api_key: SecretStr = Field(default=SecretStr(""), validation_alias="BFL_API_KEY")
    tencent_api_base_url: str = Field(
        default="https://aiart.tencentcloudapi.com",
        validation_alias="TENCENT_AIART_API_BASE_URL",
    )
    tencent_secret_id: SecretStr = Field(
        default=SecretStr(""),
        validation_alias="TENCENTCLOUD_SECRET_ID",
    )
    tencent_secret_key: SecretStr = Field(
        default=SecretStr(""),
        validation_alias="TENCENTCLOUD_SECRET_KEY",
    )
    tencent_region: str = Field(default="ap-guangzhou", validation_alias="TENCENT_REGION")
    tencent_image_logo_add: bool = Field(
        default=False,
        validation_alias="TENCENT_IMAGE_LOGO_ADD",
    )
    export_max_items: int = Field(default=1000, ge=1, le=1000, validation_alias="EXPORT_MAX_ITEMS")
    export_max_item_bytes: int = Field(
        default=50 * 1024 * 1024,
        ge=1024,
        le=1024 * 1024 * 1024,
        validation_alias="EXPORT_MAX_ITEM_BYTES",
    )
    export_max_total_bytes: int = Field(
        default=256 * 1024 * 1024,
        ge=1024,
        le=4 * 1024 * 1024 * 1024,
        validation_alias="EXPORT_MAX_TOTAL_BYTES",
    )
    export_max_package_bytes: int = Field(
        default=320 * 1024 * 1024,
        ge=1024,
        le=4 * 1024 * 1024 * 1024,
        validation_alias="EXPORT_MAX_PACKAGE_BYTES",
    )
    export_max_compression_ratio: int = Field(
        default=200,
        ge=2,
        le=1000,
        validation_alias="EXPORT_MAX_COMPRESSION_RATIO",
    )

    agent_provider: str = Field(default="openai", validation_alias="AGENT_PROVIDER")
    agent_model: str = Field(default="", validation_alias="AGENT_MODEL")
    agent_base_url: str = Field(default="", validation_alias="AGENT_BASE_URL")
    agent_api_key: SecretStr = Field(default=SecretStr(""), validation_alias="AGENT_API_KEY")
    agent_thinking_enabled: bool = Field(default=False, validation_alias="AGENT_THINKING_ENABLED")
    agent_runtime_timeout_seconds: float = Field(
        default=90.0, gt=0, le=600, validation_alias="AGENT_RUNTIME_TIMEOUT_SECONDS"
    )
    agent_worker_poll_seconds: float = Field(
        default=1.0, gt=0, le=30, validation_alias="AGENT_WORKER_POLL_SECONDS"
    )
    agent_lease_seconds: int = Field(
        default=120, ge=30, le=3600, validation_alias="AGENT_LEASE_SECONDS"
    )
    agent_heartbeat_seconds: int = Field(
        default=15, ge=5, le=600, validation_alias="AGENT_HEARTBEAT_SECONDS"
    )
    agent_max_attempts: int = Field(default=3, ge=1, le=10, validation_alias="AGENT_MAX_ATTEMPTS")
    agent_approval_ttl_seconds: int = Field(
        default=1800, ge=60, le=86_400, validation_alias="AGENT_APPROVAL_TTL_SECONDS"
    )
    agent_context_max_chars: int = Field(
        default=40_000, ge=4_000, le=200_000, validation_alias="AGENT_CONTEXT_MAX_CHARS"
    )
    agent_tool_result_max_chars: int = Field(
        default=12_000, ge=1_000, le=100_000, validation_alias="AGENT_TOOL_RESULT_MAX_CHARS"
    )
    agent_mcp_worker_timeout_seconds: int = Field(
        default=20, ge=3, le=120, validation_alias="AGENT_MCP_WORKER_TIMEOUT_SECONDS"
    )
    production_worker_poll_seconds: float = Field(
        default=1.0,
        ge=0.1,
        le=30,
        validation_alias="PRODUCTION_WORKER_POLL_SECONDS",
    )
    production_worker_lease_seconds: int = Field(
        default=120,
        ge=15,
        le=3600,
        validation_alias="PRODUCTION_WORKER_LEASE_SECONDS",
    )
    production_worker_heartbeat_seconds: int = Field(
        default=10,
        ge=1,
        le=300,
        validation_alias="PRODUCTION_WORKER_HEARTBEAT_SECONDS",
    )
    production_worker_max_attempts: int = Field(
        default=3,
        ge=1,
        le=10,
        validation_alias="PRODUCTION_WORKER_MAX_ATTEMPTS",
    )
    production_worker_backoff_seconds: float = Field(
        default=1.0,
        ge=0,
        le=300,
        validation_alias="PRODUCTION_WORKER_BACKOFF_SECONDS",
    )
    production_task_timeout_seconds: int = Field(
        default=60,
        ge=1,
        le=3600,
        validation_alias="PRODUCTION_TASK_TIMEOUT_SECONDS",
    )

    @cached_property
    def normalized_database_url(self) -> str:
        if self.database_url.startswith("postgresql://"):
            return self.database_url.replace("postgresql://", "postgresql+asyncpg://", 1)
        return self.database_url

    @cached_property
    def cors_origin_list(self) -> list[str]:
        return [origin.strip() for origin in self.cors_origins.split(",") if origin.strip()]

    @cached_property
    def agent_provider_configured(self) -> bool:
        return bool(self.agent_model.strip() and self.agent_api_key.get_secret_value().strip())

    @cached_property
    def normalized_agent_provider(self) -> str:
        return self.agent_provider.strip().lower() or "openai"

    @cached_property
    def normalized_media_provider(self) -> str:
        return self.media_provider.strip().lower()

    @cached_property
    def simulated_video_enabled(self) -> bool:
        return bool(self.environment in {"development", "test"} and self.enable_dev_simulated_video)

    @cached_property
    def ark_image_endpoint(self) -> str:
        return f"{self.ark_api_base_url.rstrip('/')}/images/generations"

    @cached_property
    def ark_provider_configured(self) -> bool:
        return bool(
            self.normalized_media_provider == "ark"
            and self.ark_image_model.strip()
            and self.ark_api_key.get_secret_value().strip()
        )

    def provider_configured(self, provider_key: str) -> bool:
        normalized = provider_key.strip().lower()
        if normalized == "ark":
            return bool(self.ark_api_key.get_secret_value().strip())
        if normalized == "dashscope":
            return bool(
                self.dashscope_api_base_url.strip()
                and self.dashscope_api_key.get_secret_value().strip()
            )
        if normalized == "bfl":
            return bool(
                self.bfl_api_base_url.strip() and self.bfl_api_key.get_secret_value().strip()
            )
        if normalized == "tencent":
            return bool(
                self.tencent_api_base_url.strip()
                and self.tencent_secret_id.get_secret_value().strip()
                and self.tencent_secret_key.get_secret_value().strip()
            )
        return False
