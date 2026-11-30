from __future__ import annotations

import asyncio
import hashlib
import hmac
import ipaddress
import re
import socket
import time
from dataclasses import dataclass
from datetime import UTC, datetime
from typing import Protocol
from urllib.parse import urljoin, urlsplit

import httpx

from app.core.config import Settings
from app.domain.media_generation import (
    DownloadedImage,
    ImageGenerationCommand,
    MediaProviderError,
    ProviderImageOutput,
    ProviderImageResult,
    ProviderUsage,
)


class SecretProvider(Protocol):
    def get_secret(self, name: str) -> str: ...


class SettingsSecretProvider:
    def __init__(self, settings: Settings) -> None:
        self.settings = settings

    def get_secret(self, name: str) -> str:
        if name == "ARK_API_KEY":
            return self.settings.ark_api_key.get_secret_value().strip()
        if name == "DASHSCOPE_API_KEY":
            return self.settings.dashscope_api_key.get_secret_value().strip()
        if name == "BFL_API_KEY":
            return self.settings.bfl_api_key.get_secret_value().strip()
        if name == "TENCENTCLOUD_SECRET_ID":
            return self.settings.tencent_secret_id.get_secret_value().strip()
        if name == "TENCENTCLOUD_SECRET_KEY":
            return self.settings.tencent_secret_key.get_secret_value().strip()
        raise KeyError(name)


def _request_id(headers: httpx.Headers) -> str:
    return (
        headers.get("x-request-id")
        or headers.get("x-tt-logid")
        or headers.get("x-volc-request-id")
        or ""
    ).strip()


def _safe_provider_message(value: object, fallback: str) -> str:
    if not isinstance(value, str):
        return fallback
    compact = re.sub(r"\s+", " ", value).strip()
    return compact[:240] or fallback


def _error_classification(status_code: int, code: str, message: str) -> str:
    lowered = f"{code} {message}".lower()
    if any(
        token in lowered
        for token in (
            "sensitive",
            "moderation",
            "policy",
            "data_inspection_failed",
            "data-inspection-failed",
            "ipinfringement",
            "审核",
            "敏感",
        )
    ):
        return "MODERATION"
    if any(token in lowered for token in ("modelnotopen", "not activated", "model not open")):
        return "AUTH"
    if status_code == 401 or status_code == 403:
        return "AUTH"
    if status_code == 402:
        return "QUOTA"
    if status_code == 429:
        return "RATE_LIMIT"
    if status_code >= 500:
        return "PROVIDER_UNAVAILABLE"
    return "INVALID_REQUEST"


class ArkImageProvider:
    provider_key = "ark"

    def __init__(
        self,
        *,
        base_url: str,
        model_key: str,
        secret_provider: SecretProvider,
        timeout_seconds: float,
        watermark: bool,
        client: httpx.AsyncClient | None = None,
    ) -> None:
        self.base_url = base_url.rstrip("/")
        self.model_key = model_key.strip()
        self.endpoint_url = f"{self.base_url}/images/generations"
        self.secret_provider = secret_provider
        self.timeout_seconds = timeout_seconds
        self.watermark = watermark
        self.client = client
        self.capabilities = {
            "media_type": "IMAGE",
            "input_modalities": ["TEXT"],
            "reference_images": False,
            "image_count": 1,
            "response_format": "url",
            "output_formats": ["png", "jpeg"],
            "resumable_submission": False,
            "download_retry": True,
            "pricing": "UNPRICED",
        }

    @property
    def configured(self) -> bool:
        return bool(self.model_key and self.secret_provider.get_secret("ARK_API_KEY"))

    @classmethod
    def from_settings(
        cls,
        settings: Settings,
        *,
        client: httpx.AsyncClient | None = None,
    ) -> ArkImageProvider:
        return cls(
            base_url=settings.ark_api_base_url,
            model_key=settings.ark_image_model,
            secret_provider=SettingsSecretProvider(settings),
            timeout_seconds=settings.ark_image_timeout_seconds,
            watermark=settings.ark_image_watermark,
            client=client,
        )

    async def generate_image(self, command: ImageGenerationCommand) -> ProviderImageResult:
        if not self.configured:
            raise MediaProviderError(
                "CONFIGURATION",
                "MEDIA_PROVIDER_NOT_CONFIGURED",
                "Ark 图片 Provider 未配置密钥或模型",
            )
        prompt = command.prompt
        if command.negative_prompt:
            prompt = f"{prompt}\n\n避免以下内容：{command.negative_prompt}"
        payload: dict[str, object] = {
            "model": self.model_key,
            "prompt": prompt,
            "response_format": "url",
            "size": f"{command.width}x{command.height}",
            "output_format": command.output_format,
            "watermark": self.watermark,
        }
        if command.seed is not None:
            payload["seed"] = command.seed
        headers = {
            "Authorization": f"Bearer {self.secret_provider.get_secret('ARK_API_KEY')}",
            "Content-Type": "application/json",
            "Accept": "application/json",
        }
        started = time.perf_counter()
        owned_client = self.client is None
        client = self.client or httpx.AsyncClient(
            timeout=httpx.Timeout(self.timeout_seconds),
            follow_redirects=False,
        )
        try:
            response = await client.post(self.endpoint_url, headers=headers, json=payload)
        except httpx.ConnectTimeout as exc:
            raise MediaProviderError(
                "CONNECT_TIMEOUT",
                "PROVIDER_CONNECT_TIMEOUT",
                "连接 Ark 图片 Provider 超时",
                retryable=True,
                duration_ms=int((time.perf_counter() - started) * 1000),
            ) from exc
        except httpx.ConnectError as exc:
            raise MediaProviderError(
                "CONNECT_ERROR",
                "PROVIDER_CONNECT_ERROR",
                "无法连接 Ark 图片 Provider",
                retryable=True,
                duration_ms=int((time.perf_counter() - started) * 1000),
            ) from exc
        except httpx.TimeoutException as exc:
            raise MediaProviderError(
                "READ_TIMEOUT",
                "PROVIDER_SUBMISSION_UNKNOWN",
                "Ark 图片请求已发出但等待响应超时",
                submission_possible=True,
                duration_ms=int((time.perf_counter() - started) * 1000),
            ) from exc
        finally:
            if owned_client:
                await client.aclose()

        duration_ms = int((time.perf_counter() - started) * 1000)
        request_id = _request_id(response.headers)
        if response.status_code >= 400:
            code = f"ARK_HTTP_{response.status_code}"
            message = response.text[:500]
            try:
                body = response.json()
                error = body.get("error", {}) if isinstance(body, dict) else {}
                code = str(error.get("code") or error.get("type") or code)
                message = _safe_provider_message(error.get("message"), message)
            except ValueError:
                pass
            classification = _error_classification(response.status_code, code, message)
            raise MediaProviderError(
                classification,
                code,
                message,
                retryable=response.status_code == 429 or response.status_code >= 500,
                submission_possible=response.status_code >= 500,
                http_status=response.status_code,
                request_id=request_id or None,
                duration_ms=duration_ms,
            )
        try:
            body = response.json()
            data = body["data"]
            item = data[0]
            usage = body.get("usage", {})
            provider_output = ProviderImageOutput(
                url=str(item["url"]),
                width=int(str(item["size"]).split("x", 1)[0]),
                height=int(str(item["size"]).split("x", 1)[1]),
                output_format=str(item.get("output_format") or command.output_format),
                background=(
                    str(item["background"]) if item.get("background") is not None else None
                ),
            )
            if not provider_output.url.startswith(("https://", "http://")):
                raise ValueError("invalid provider result URL")
            normalized_usage = ProviderUsage(
                generated_images=int(usage.get("generated_images", 0)),
                input_images=int(usage.get("input_images", 0)),
                input_tokens=int(usage.get("input_tokens", 0)),
                output_tokens=int(usage.get("output_tokens", 0)),
                total_tokens=int(usage.get("total_tokens", 0)),
            )
        except (KeyError, IndexError, TypeError, ValueError) as exc:
            raise MediaProviderError(
                "RESPONSE_INVALID",
                "PROVIDER_RESPONSE_INVALID",
                "Ark 图片响应缺少有效 data/usage/size",
                submission_possible=True,
                http_status=response.status_code,
                request_id=request_id or None,
                duration_ms=duration_ms,
            ) from exc
        body_request_id = body.get("request_id") if isinstance(body, dict) else None
        request_id = request_id or str(body_request_id or "").strip()
        if not request_id:
            raise MediaProviderError(
                "RESPONSE_INVALID",
                "PROVIDER_REQUEST_ID_MISSING",
                "Ark 图片成功响应缺少 request id",
                submission_possible=True,
                http_status=response.status_code,
                duration_ms=duration_ms,
            )
        return ProviderImageResult(
            provider_request_id=request_id,
            http_status=response.status_code,
            duration_ms=duration_ms,
            model=str(body.get("model") or self.model_key),
            output=provider_output,
            usage=normalized_usage,
        )


def _parse_error(
    response: httpx.Response,
    *,
    submission_possible: bool = False,
) -> MediaProviderError:
    request_id = _request_id(response.headers) or None
    status_code = response.status_code
    code = f"PROVIDER_HTTP_{status_code}"
    message = response.text[:500]
    try:
        body = response.json()
        error = body.get("error", body.get("Response", {}).get("Error", {}))
        if isinstance(error, dict):
            code = str(error.get("code") or error.get("Code") or code)
            message = _safe_provider_message(
                error.get("message") or error.get("Message"),
                message,
            )
    except ValueError:
        pass
    classification = _error_classification(status_code, code, message)
    return MediaProviderError(
        classification,
        code,
        message,
        retryable=status_code == 429 or status_code >= 500,
        submission_possible=submission_possible or status_code >= 500,
        http_status=status_code,
        request_id=request_id,
    )


class DashScopeQwenImageProvider:
    provider_key = "dashscope"

    def __init__(
        self,
        *,
        base_url: str,
        model_key: str,
        secret_provider: SecretProvider,
        timeout_seconds: float,
        client: httpx.AsyncClient | None = None,
    ) -> None:
        self.base_url = base_url.rstrip("/")
        self.model_key = model_key.strip()
        self.endpoint_url = f"{self.base_url}/services/aigc/multimodal-generation/generation"
        self.secret_provider = secret_provider
        self.timeout_seconds = timeout_seconds
        self.client = client
        self.capabilities = {
            "media_type": "IMAGE",
            "input_modalities": ["TEXT", "IMAGE"],
            "reference_images": True,
            "image_count": 1,
            "response_format": "url",
            "output_formats": ["png"],
            "pricing": "UNPRICED",
        }

    @property
    def configured(self) -> bool:
        return bool(
            self.base_url
            and self.model_key
            and self.secret_provider.get_secret("DASHSCOPE_API_KEY")
        )

    async def generate_image(self, command: ImageGenerationCommand) -> ProviderImageResult:
        if not self.configured:
            raise MediaProviderError(
                "CONFIGURATION",
                "MEDIA_PROVIDER_NOT_CONFIGURED",
                "阿里百炼图片 Provider 未配置 Base URL 或 API Key",
            )
        payload = {
            "model": self.model_key,
            "input": {
                "messages": [
                    {
                        "role": "user",
                        "content": [{"text": command.prompt}],
                    }
                ]
            },
            "parameters": {
                "negative_prompt": command.negative_prompt,
                "size": f"{command.width}*{command.height}",
                "n": 1,
                "prompt_extend": False,
                "watermark": False,
            },
        }
        if command.seed is not None:
            payload["parameters"]["seed"] = command.seed
        headers = {
            "Authorization": (f"Bearer {self.secret_provider.get_secret('DASHSCOPE_API_KEY')}"),
            "Content-Type": "application/json",
        }
        started = time.perf_counter()
        owned_client = self.client is None
        client = self.client or httpx.AsyncClient(
            timeout=httpx.Timeout(self.timeout_seconds),
            follow_redirects=False,
        )
        try:
            response = await client.post(self.endpoint_url, headers=headers, json=payload)
        except httpx.ConnectTimeout as exc:
            raise MediaProviderError(
                "CONNECT_TIMEOUT",
                "MEDIA_PROVIDER_CONNECT_TIMEOUT",
                "连接阿里百炼图片 Provider 超时",
                retryable=True,
                duration_ms=int((time.perf_counter() - started) * 1000),
            ) from exc
        except httpx.ConnectError as exc:
            raise MediaProviderError(
                "CONNECT_ERROR",
                "MEDIA_PROVIDER_CONNECT_ERROR",
                "无法连接阿里百炼图片 Provider",
                retryable=True,
                duration_ms=int((time.perf_counter() - started) * 1000),
            ) from exc
        except httpx.TimeoutException as exc:
            raise MediaProviderError(
                "READ_TIMEOUT",
                "MEDIA_PROVIDER_SUBMISSION_UNKNOWN",
                "阿里百炼图片请求已发出但等待响应超时",
                submission_possible=True,
                duration_ms=int((time.perf_counter() - started) * 1000),
            ) from exc
        finally:
            if owned_client:
                await client.aclose()

        duration_ms = int((time.perf_counter() - started) * 1000)
        if response.status_code >= 400:
            raise _parse_error(response)
        try:
            body = response.json()
            content = body["output"]["choices"][0]["message"]["content"]
            image = next(
                item["image"]
                for item in content
                if isinstance(item, dict) and isinstance(item.get("image"), str)
            )
            usage = body.get("usage", {})
            output = ProviderImageOutput(
                url=image,
                width=command.width,
                height=command.height,
                output_format="png",
            )
            normalized_usage = ProviderUsage(
                generated_images=1,
                input_images=int(body.get("usage", {}).get("input_images", 0)),
                input_tokens=int(usage.get("input_tokens", 0)),
                output_tokens=int(usage.get("output_tokens", 0)),
                total_tokens=int(usage.get("total_tokens", 0)),
            )
            request_id = str(body.get("request_id") or _request_id(response.headers) or "")
            if not request_id:
                raise ValueError("missing request id")
        except (KeyError, IndexError, StopIteration, TypeError, ValueError) as exc:
            raise MediaProviderError(
                "RESPONSE_INVALID",
                "PROVIDER_RESPONSE_INVALID",
                "阿里百炼图片响应缺少有效图像或 request id",
                submission_possible=True,
                http_status=response.status_code,
                request_id=_request_id(response.headers) or None,
                duration_ms=duration_ms,
            ) from exc
        return ProviderImageResult(
            provider_request_id=request_id,
            http_status=response.status_code,
            duration_ms=duration_ms,
            model=str(body.get("model") or self.model_key),
            output=output,
            usage=normalized_usage,
        )


class BflImageProvider:
    provider_key = "bfl"

    def __init__(
        self,
        *,
        base_url: str,
        model_key: str,
        secret_provider: SecretProvider,
        timeout_seconds: float,
        poll_seconds: float,
        client: httpx.AsyncClient | None = None,
    ) -> None:
        self.base_url = base_url.rstrip("/")
        self.model_key = model_key.strip()
        self.endpoint_url = f"{self.base_url}/{self.model_key}"
        self.secret_provider = secret_provider
        self.timeout_seconds = timeout_seconds
        self.poll_seconds = poll_seconds
        self.client = client
        self.capabilities = {
            "media_type": "IMAGE",
            "input_modalities": ["TEXT", "IMAGE"],
            "reference_images": True,
            "image_count": 1,
            "response_format": "polling_url",
            "output_formats": ["png", "jpeg", "webp"],
            "pricing": "UNPRICED",
        }

    @property
    def configured(self) -> bool:
        return bool(
            self.base_url and self.model_key and self.secret_provider.get_secret("BFL_API_KEY")
        )

    def _safe_poll_url(self, value: str) -> str:
        parsed = urlsplit(value)
        api_host = urlsplit(self.base_url).hostname
        if parsed.scheme != "https" or parsed.hostname != api_host:
            raise MediaProviderError(
                "RESPONSE_INVALID",
                "PROVIDER_POLL_URL_REJECTED",
                "FLUX 轮询 URL 不是配置的官方 HTTPS 主机",
                submission_possible=True,
            )
        return value

    async def generate_image(self, command: ImageGenerationCommand) -> ProviderImageResult:
        if not self.configured:
            raise MediaProviderError(
                "CONFIGURATION",
                "MEDIA_PROVIDER_NOT_CONFIGURED",
                "FLUX 图片 Provider 未配置 Base URL 或 API Key",
            )
        key = self.secret_provider.get_secret("BFL_API_KEY")
        headers = {"x-key": key, "Content-Type": "application/json"}
        payload: dict[str, object] = {
            "prompt": (
                f"{command.prompt}\n\n避免：{command.negative_prompt}"
                if command.negative_prompt
                else command.prompt
            ),
            "width": command.width,
            "height": command.height,
            "output_format": command.output_format,
        }
        if command.seed is not None:
            payload["seed"] = command.seed
        owned_client = self.client is None
        client = self.client or httpx.AsyncClient(
            timeout=httpx.Timeout(self.timeout_seconds),
            follow_redirects=False,
        )
        started = time.perf_counter()
        try:
            response = await client.post(self.endpoint_url, headers=headers, json=payload)
            if response.status_code >= 400:
                raise _parse_error(response)
            try:
                body = response.json()
                request_id = str(body["id"])
                polling_url = self._safe_poll_url(str(body["polling_url"]))
            except (KeyError, TypeError, ValueError) as exc:
                raise MediaProviderError(
                    "RESPONSE_INVALID",
                    "PROVIDER_RESPONSE_INVALID",
                    "FLUX 提交响应缺少 task id 或 polling URL",
                    submission_possible=True,
                    http_status=response.status_code,
                    request_id=_request_id(response.headers) or None,
                ) from exc
            deadline = time.monotonic() + self.timeout_seconds
            result_body: dict[str, object] | None = None
            while time.monotonic() < deadline:
                await asyncio.sleep(self.poll_seconds)
                poll = await client.get(polling_url, headers={"x-key": key})
                if poll.status_code >= 400:
                    raise _parse_error(poll, submission_possible=True)
                try:
                    result_body = poll.json()
                except ValueError as exc:
                    raise MediaProviderError(
                        "RESPONSE_INVALID",
                        "PROVIDER_POLL_RESPONSE_INVALID",
                        "FLUX 轮询响应不是有效 JSON",
                        submission_possible=True,
                        http_status=poll.status_code,
                        request_id=request_id,
                    ) from exc
                status = str(result_body.get("status", ""))
                if status == "Ready":
                    break
                if status in {"Request Moderated", "Content Moderated"}:
                    raise MediaProviderError(
                        "MODERATION",
                        "PROVIDER_CONTENT_REJECTED",
                        "FLUX 请求被内容审核拒绝",
                        http_status=poll.status_code,
                        request_id=request_id,
                    )
                if status in {"Error", "No Card Generated"}:
                    raise MediaProviderError(
                        "PROVIDER_UNAVAILABLE",
                        "PROVIDER_GENERATION_FAILED",
                        f"FLUX 任务失败状态：{status}",
                        http_status=poll.status_code,
                        request_id=request_id,
                    )
            if not result_body or result_body.get("status") != "Ready":
                raise MediaProviderError(
                    "READ_TIMEOUT",
                    "MEDIA_PROVIDER_SUBMISSION_UNKNOWN",
                    "FLUX 任务已提交但轮询超时",
                    submission_possible=True,
                    request_id=request_id,
                )
            result = result_body.get("result", {})
            sample = result.get("sample") if isinstance(result, dict) else None
            if not isinstance(sample, str):
                raise ValueError("missing sample")
            output = ProviderImageOutput(
                url=sample,
                width=command.width,
                height=command.height,
                output_format=command.output_format,
            )
            usage = ProviderUsage(1, 0, 0, 0, 0)
            return ProviderImageResult(
                provider_request_id=request_id,
                http_status=200,
                duration_ms=int((time.perf_counter() - started) * 1000),
                model=self.model_key,
                output=output,
                usage=usage,
            )
        except MediaProviderError:
            raise
        except httpx.TimeoutException as exc:
            raise MediaProviderError(
                "READ_TIMEOUT",
                "MEDIA_PROVIDER_SUBMISSION_UNKNOWN",
                "FLUX 请求或轮询超时",
                submission_possible=True,
                duration_ms=int((time.perf_counter() - started) * 1000),
            ) from exc
        except httpx.HTTPError as exc:
            raise MediaProviderError(
                "CONNECT_ERROR",
                "MEDIA_PROVIDER_CONNECT_ERROR",
                "FLUX 图片 Provider 连接失败",
                retryable=True,
                duration_ms=int((time.perf_counter() - started) * 1000),
            ) from exc
        finally:
            if owned_client:
                await client.aclose()


def _tencent_authorization(
    *,
    secret_id: str,
    secret_key: str,
    timestamp: int,
    host: str,
    action: str,
    payload: bytes,
) -> str:
    date = datetime.fromtimestamp(timestamp, UTC).strftime("%Y-%m-%d")
    canonical_headers = (
        f"content-type:application/json; charset=utf-8\nhost:{host}\nx-tc-action:{action.lower()}\n"
    )
    signed_headers = "content-type;host;x-tc-action"
    canonical_request = (
        f"POST\n/\n\n{canonical_headers}\n{signed_headers}\n{hashlib.sha256(payload).hexdigest()}"
    )
    credential_scope = f"{date}/aiart/tc3_request"
    string_to_sign = (
        "TC3-HMAC-SHA256\n"
        f"{timestamp}\n"
        f"{credential_scope}\n"
        f"{hashlib.sha256(canonical_request.encode()).hexdigest()}"
    )

    def derive(key: bytes, message: str) -> bytes:
        return hmac.new(key, message.encode(), hashlib.sha256).digest()

    secret_date = derive(secret_key.encode(), date)
    secret_service = derive(secret_date, "aiart")
    secret_signing = derive(secret_service, "tc3_request")
    signature = hmac.new(
        secret_signing,
        string_to_sign.encode(),
        hashlib.sha256,
    ).hexdigest()
    return (
        "TC3-HMAC-SHA256 "
        f"Credential={secret_id}/{credential_scope}, "
        f"SignedHeaders={signed_headers}, Signature={signature}"
    )


class TencentHunyuanImageProvider:
    provider_key = "tencent"
    action = "TextToImageLite"
    version = "2022-12-29"

    def __init__(
        self,
        *,
        base_url: str,
        model_key: str,
        region: str,
        logo_add: bool,
        secret_provider: SecretProvider,
        timeout_seconds: float,
        client: httpx.AsyncClient | None = None,
    ) -> None:
        self.base_url = base_url.rstrip("/")
        self.endpoint_url = self.base_url or "https://aiart.tencentcloudapi.com"
        self.model_key = model_key.strip()
        self.region = region
        self.logo_add = logo_add
        self.secret_provider = secret_provider
        self.timeout_seconds = timeout_seconds
        self.client = client
        self.capabilities = {
            "media_type": "IMAGE",
            "input_modalities": ["TEXT"],
            "reference_images": False,
            "image_count": 1,
            "response_format": "url",
            "output_formats": ["png", "jpeg"],
            "pricing": "UNPRICED",
        }

    @property
    def configured(self) -> bool:
        return bool(
            self.secret_provider.get_secret("TENCENTCLOUD_SECRET_ID")
            and self.secret_provider.get_secret("TENCENTCLOUD_SECRET_KEY")
        )

    async def generate_image(self, command: ImageGenerationCommand) -> ProviderImageResult:
        if not self.configured:
            raise MediaProviderError(
                "CONFIGURATION",
                "MEDIA_PROVIDER_NOT_CONFIGURED",
                "腾讯混元图片 Provider 未配置 SecretId/SecretKey",
            )
        parsed = urlsplit(self.endpoint_url)
        if parsed.scheme != "https" or not parsed.hostname:
            raise MediaProviderError(
                "CONFIGURATION",
                "MEDIA_PROVIDER_ENDPOINT_INVALID",
                "腾讯混元图片 Provider 必须使用官方 HTTPS endpoint",
            )
        host = parsed.netloc
        timestamp = int(time.time())
        payload_object = {
            "Prompt": command.prompt,
            "NegativePrompt": command.negative_prompt,
            "Resolution": f"{command.width}:{command.height}",
            "LogoAdd": 1 if self.logo_add else 0,
            "RspImgType": "url",
        }
        if command.seed is not None:
            payload_object["Seed"] = command.seed
        payload = json_bytes(payload_object)
        headers = {
            "Authorization": _tencent_authorization(
                secret_id=self.secret_provider.get_secret("TENCENTCLOUD_SECRET_ID"),
                secret_key=self.secret_provider.get_secret("TENCENTCLOUD_SECRET_KEY"),
                timestamp=timestamp,
                host=host,
                action=self.action,
                payload=payload,
            ),
            "Content-Type": "application/json; charset=utf-8",
            "Host": host,
            "X-TC-Action": self.action,
            "X-TC-Version": self.version,
            "X-TC-Timestamp": str(timestamp),
            "X-TC-Region": self.region,
        }
        started = time.perf_counter()
        owned_client = self.client is None
        client = self.client or httpx.AsyncClient(
            timeout=httpx.Timeout(self.timeout_seconds),
            follow_redirects=False,
        )
        try:
            response = await client.post(self.endpoint_url, headers=headers, content=payload)
        except httpx.TimeoutException as exc:
            raise MediaProviderError(
                "READ_TIMEOUT",
                "MEDIA_PROVIDER_SUBMISSION_UNKNOWN",
                "腾讯混元图片请求已发出但等待响应超时",
                submission_possible=True,
                duration_ms=int((time.perf_counter() - started) * 1000),
            ) from exc
        except httpx.HTTPError as exc:
            raise MediaProviderError(
                "CONNECT_ERROR",
                "MEDIA_PROVIDER_CONNECT_ERROR",
                "无法连接腾讯混元图片 Provider",
                retryable=True,
                duration_ms=int((time.perf_counter() - started) * 1000),
            ) from exc
        finally:
            if owned_client:
                await client.aclose()

        duration_ms = int((time.perf_counter() - started) * 1000)
        if response.status_code >= 400:
            raise _parse_error(response)
        try:
            body = response.json()
            provider_body = body["Response"]
            if isinstance(provider_body.get("Error"), dict):
                code = str(provider_body["Error"].get("Code", "TENCENT_PROVIDER_ERROR"))
                message = str(provider_body["Error"].get("Message", "腾讯混元图片调用失败"))
                classification = _error_classification(200, code, message)
                raise MediaProviderError(
                    classification,
                    code,
                    message,
                    request_id=str(provider_body.get("RequestId") or "") or None,
                    http_status=response.status_code,
                    duration_ms=duration_ms,
                )
            result_image = str(provider_body["ResultImage"])
            request_id = str(provider_body["RequestId"])
        except MediaProviderError:
            raise
        except (KeyError, TypeError, ValueError) as exc:
            raise MediaProviderError(
                "RESPONSE_INVALID",
                "PROVIDER_RESPONSE_INVALID",
                "腾讯混元图片响应缺少 ResultImage 或 RequestId",
                submission_possible=True,
                http_status=response.status_code,
                duration_ms=duration_ms,
            ) from exc
        output = ProviderImageOutput(
            url=result_image,
            width=command.width,
            height=command.height,
            output_format=command.output_format,
        )
        return ProviderImageResult(
            provider_request_id=request_id,
            http_status=response.status_code,
            duration_ms=duration_ms,
            model=self.model_key,
            output=output,
            usage=ProviderUsage(1, 0, 0, 0, 0),
        )


def json_bytes(value: dict[str, object]) -> bytes:
    import json

    return json.dumps(
        value,
        ensure_ascii=False,
        separators=(",", ":"),
    ).encode()


def _validate_public_https_url(url: str) -> None:
    parsed = urlsplit(url)
    if parsed.scheme != "https":
        raise MediaProviderError(
            "DOWNLOAD_REJECTED",
            "MEDIA_DOWNLOAD_SCHEME_REJECTED",
            "图片下载 URL 必须使用 HTTPS",
        )
    if parsed.username or parsed.password or parsed.port not in {None, 443}:
        raise MediaProviderError(
            "DOWNLOAD_REJECTED",
            "MEDIA_DOWNLOAD_AUTHORITY_REJECTED",
            "图片下载 URL 包含不允许的认证信息或端口",
        )
    host = parsed.hostname or ""
    if not host:
        raise MediaProviderError(
            "DOWNLOAD_REJECTED",
            "MEDIA_DOWNLOAD_HOST_REJECTED",
            "图片下载 URL 缺少主机",
        )


async def _assert_public_dns(host: str) -> None:
    try:
        addresses = await asyncio.to_thread(socket.getaddrinfo, host, 443, type=socket.SOCK_STREAM)
    except OSError as exc:
        raise MediaProviderError(
            "DOWNLOAD_REJECTED",
            "MEDIA_DOWNLOAD_DNS_FAILED",
            "无法解析图片下载主机",
        ) from exc
    for item in addresses:
        ip = ipaddress.ip_address(item[4][0])
        if not ip.is_global or ip.is_multicast:
            raise MediaProviderError(
                "DOWNLOAD_REJECTED",
                "MEDIA_DOWNLOAD_PRIVATE_ADDRESS",
                "图片下载 URL 指向非公网地址",
            )


class SecureImageDownloader:
    allowed_mime_types = frozenset({"image/png", "image/jpeg", "image/webp"})

    def __init__(
        self,
        *,
        max_bytes: int,
        timeout_seconds: float,
        max_redirects: int = 3,
        client: httpx.AsyncClient | None = None,
    ) -> None:
        self.max_bytes = max_bytes
        self.timeout_seconds = timeout_seconds
        self.max_redirects = max_redirects
        self.client = client

    @classmethod
    def from_settings(
        cls,
        settings: Settings,
        *,
        client: httpx.AsyncClient | None = None,
    ) -> SecureImageDownloader:
        return cls(
            max_bytes=settings.ark_image_max_output_bytes,
            timeout_seconds=settings.ark_image_download_timeout_seconds,
            max_redirects=settings.ark_image_max_redirects,
            client=client,
        )

    async def download(self, url: str) -> DownloadedImage:
        started = time.perf_counter()
        current_url = url
        owned_client = self.client is None
        client = self.client or httpx.AsyncClient(
            timeout=httpx.Timeout(self.timeout_seconds),
            follow_redirects=False,
        )
        try:
            for redirect_count in range(self.max_redirects + 1):
                _validate_public_https_url(current_url)
                host = urlsplit(current_url).hostname
                assert host
                await _assert_public_dns(host)
                async with client.stream(
                    "GET",
                    current_url,
                    headers={"Accept": "image/png,image/jpeg,image/webp"},
                ) as response:
                    if response.status_code in {301, 302, 303, 307, 308}:
                        if redirect_count >= self.max_redirects:
                            raise MediaProviderError(
                                "DOWNLOAD_FAILED",
                                "MEDIA_DOWNLOAD_REDIRECT_LIMIT",
                                "图片下载重定向次数过多",
                                retryable=True,
                            )
                        location = response.headers.get("location")
                        if not location:
                            raise MediaProviderError(
                                "DOWNLOAD_FAILED",
                                "MEDIA_DOWNLOAD_REDIRECT_INVALID",
                                "图片下载重定向缺少 Location",
                                retryable=True,
                            )
                        current_url = urljoin(current_url, location)
                        continue
                    if response.status_code >= 400:
                        raise MediaProviderError(
                            "DOWNLOAD_FAILED",
                            "MEDIA_DOWNLOAD_HTTP_ERROR",
                            f"图片下载返回 HTTP {response.status_code}",
                            retryable=response.status_code >= 500 or response.status_code == 429,
                        )
                    content_type = response.headers.get("content-type", "").split(";", 1)[0]
                    content_type = content_type.strip().lower()
                    if content_type not in self.allowed_mime_types:
                        raise MediaProviderError(
                            "DOWNLOAD_FAILED",
                            "MEDIA_DOWNLOAD_MIME_REJECTED",
                            "图片下载响应 MIME 不受支持",
                        )
                    content_length = response.headers.get("content-length")
                    if content_length and int(content_length) > self.max_bytes:
                        raise MediaProviderError(
                            "OUTPUT_TOO_LARGE",
                            "MEDIA_DOWNLOAD_TOO_LARGE",
                            "图片超过允许的最大字节数",
                        )
                    chunks: list[bytes] = []
                    total = 0
                    async for chunk in response.aiter_bytes():
                        total += len(chunk)
                        if total > self.max_bytes:
                            raise MediaProviderError(
                                "OUTPUT_TOO_LARGE",
                                "MEDIA_DOWNLOAD_TOO_LARGE",
                                "图片超过允许的最大字节数",
                            )
                        chunks.append(chunk)
                    data = b"".join(chunks)
                    if not data:
                        raise MediaProviderError(
                            "DOWNLOAD_FAILED",
                            "MEDIA_DOWNLOAD_EMPTY",
                            "图片下载内容为空",
                            retryable=True,
                        )
                    return DownloadedImage(
                        data=data,
                        mime_type=content_type,
                        final_url=current_url,
                        duration_ms=int((time.perf_counter() - started) * 1000),
                    )
        except MediaProviderError:
            raise
        except httpx.TimeoutException as exc:
            raise MediaProviderError(
                "DOWNLOAD_FAILED",
                "MEDIA_DOWNLOAD_TIMEOUT",
                "图片下载超时",
                retryable=True,
            ) from exc
        except httpx.HTTPError as exc:
            raise MediaProviderError(
                "DOWNLOAD_FAILED",
                "MEDIA_DOWNLOAD_TRANSPORT_ERROR",
                "图片下载连接失败",
                retryable=True,
            ) from exc
        finally:
            if owned_client:
                await client.aclose()
        raise MediaProviderError(
            "DOWNLOAD_FAILED",
            "MEDIA_DOWNLOAD_FAILED",
            "图片下载未完成",
            retryable=True,
        )


@dataclass(frozen=True)
class ValidatedImage:
    mime_type: str
    output_format: str
    width: int
    height: int
    sha256: str
    size_bytes: int


def validate_image_bytes(
    data: bytes,
    declared_mime_type: str,
    *,
    max_width: int,
    max_height: int,
) -> ValidatedImage:
    width = height = 0
    detected_mime = ""
    output_format = ""
    if data.startswith(b"\x89PNG\r\n\x1a\n") and len(data) >= 24:
        width = int.from_bytes(data[16:20], "big")
        height = int.from_bytes(data[20:24], "big")
        detected_mime, output_format = "image/png", "png"
    elif data.startswith(b"\xff\xd8\xff"):
        detected_mime, output_format = "image/jpeg", "jpeg"
        offset = 2
        while offset + 9 < len(data):
            if data[offset] != 0xFF:
                offset += 1
                continue
            marker = data[offset + 1]
            if marker in {0xD8, 0xD9}:
                offset += 2
                continue
            if offset + 4 > len(data):
                break
            segment_length = int.from_bytes(data[offset + 2 : offset + 4], "big")
            if segment_length < 2 or offset + segment_length > len(data):
                break
            if marker in {
                0xC0,
                0xC1,
                0xC2,
                0xC3,
                0xC5,
                0xC6,
                0xC7,
                0xC9,
                0xCA,
                0xCB,
                0xCD,
                0xCE,
                0xCF,
            }:
                height = int.from_bytes(data[offset + 5 : offset + 7], "big")
                width = int.from_bytes(data[offset + 7 : offset + 9], "big")
                break
            offset += segment_length
    elif data.startswith(b"RIFF") and data[8:12] == b"WEBP":
        detected_mime, output_format = "image/webp", "webp"
        if data[12:16] == b"VP8X" and len(data) >= 30:
            width = int.from_bytes(data[24:27], "little") + 1
            height = int.from_bytes(data[27:30], "little") + 1
    if not detected_mime:
        raise MediaProviderError(
            "OUTPUT_INVALID",
            "MEDIA_IMAGE_HEADER_INVALID",
            "下载内容无法识别为受支持的图片",
        )
    if detected_mime != declared_mime_type:
        raise MediaProviderError(
            "OUTPUT_INVALID",
            "MEDIA_IMAGE_MIME_MISMATCH",
            "下载响应 MIME 与图片文件头不一致",
        )
    if width <= 0 or height <= 0:
        raise MediaProviderError(
            "OUTPUT_INVALID",
            "MEDIA_IMAGE_DIMENSIONS_INVALID",
            "无法从图片文件头读取有效尺寸",
        )
    if width > max_width or height > max_height:
        raise MediaProviderError(
            "OUTPUT_INVALID",
            "MEDIA_IMAGE_DIMENSIONS_TOO_LARGE",
            "图片宽高超过项目允许上限",
        )
    return ValidatedImage(
        mime_type=detected_mime,
        output_format=output_format,
        width=width,
        height=height,
        sha256=hashlib.sha256(data).hexdigest(),
        size_bytes=len(data),
    )
