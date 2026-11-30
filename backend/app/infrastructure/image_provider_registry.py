from __future__ import annotations

from app.core.config import Settings
from app.core.errors import ApiError
from app.domain.media_generation import ImageProviderPort
from app.infrastructure.media_providers import (
    ArkImageProvider,
    BflImageProvider,
    DashScopeQwenImageProvider,
    SettingsSecretProvider,
    TencentHunyuanImageProvider,
)


def image_provider_endpoint(settings: Settings, provider_key: str) -> str:
    normalized = provider_key.strip().lower()
    if normalized == "ark":
        return settings.ark_image_endpoint
    if normalized == "dashscope":
        if not settings.dashscope_api_base_url.strip():
            return ""
        return (
            f"{settings.dashscope_api_base_url.rstrip('/')}"
            "/services/aigc/multimodal-generation/generation"
        )
    if normalized == "bfl":
        return settings.bfl_api_base_url
    if normalized == "tencent":
        return settings.tencent_api_base_url
    raise ApiError(
        503,
        "MEDIA_PROVIDER_ADAPTER_UNAVAILABLE",
        f"Provider {provider_key} 没有已实现的官方 Adapter",
    )


def build_image_provider(
    settings: Settings,
    *,
    provider_key: str,
    provider_model_key: str,
) -> ImageProviderPort:
    normalized = provider_key.strip().lower()
    secret_provider = SettingsSecretProvider(settings)
    if normalized == "ark":
        return ArkImageProvider(
            base_url=settings.ark_api_base_url,
            model_key=provider_model_key,
            secret_provider=secret_provider,
            timeout_seconds=settings.media_provider_timeout_seconds,
            watermark=settings.ark_image_watermark,
        )
    if normalized == "dashscope":
        if provider_model_key not in {
            "qwen-image-2.0",
            "qwen-image-2.0-pro",
            "qwen-image-2.1-pro",
            "qwen-image-2.1-turbo",
            "qwen-image-3.0",
            "qwen-image-3.0-pro",
        }:
            raise ApiError(
                503,
                "MEDIA_PROVIDER_ADAPTER_UNAVAILABLE",
                "当前阿里百炼 Adapter 尚未实现该模型协议",
            )
        return DashScopeQwenImageProvider(
            base_url=settings.dashscope_api_base_url,
            model_key=provider_model_key,
            secret_provider=secret_provider,
            timeout_seconds=settings.media_provider_timeout_seconds,
        )
    if normalized == "bfl":
        return BflImageProvider(
            base_url=settings.bfl_api_base_url,
            model_key=provider_model_key,
            secret_provider=secret_provider,
            timeout_seconds=settings.media_provider_timeout_seconds,
            poll_seconds=settings.media_provider_poll_seconds,
        )
    if normalized == "tencent":
        if provider_model_key != "TextToImageLite":
            raise ApiError(
                503,
                "MEDIA_PROVIDER_ADAPTER_UNAVAILABLE",
                "当前腾讯混元 Adapter 尚未实现该模型协议",
            )
        return TencentHunyuanImageProvider(
            base_url=settings.tencent_api_base_url,
            model_key=provider_model_key,
            region=settings.tencent_region,
            logo_add=settings.tencent_image_logo_add,
            secret_provider=secret_provider,
            timeout_seconds=settings.media_provider_timeout_seconds,
        )
    raise ApiError(
        503,
        "MEDIA_PROVIDER_ADAPTER_UNAVAILABLE",
        f"Provider {provider_key} 没有已实现的官方 Adapter",
    )
