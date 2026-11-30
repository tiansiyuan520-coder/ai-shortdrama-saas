from __future__ import annotations

from dataclasses import dataclass
from typing import Protocol


@dataclass(frozen=True)
class ImageGenerationCommand:
    prompt: str
    negative_prompt: str
    width: int
    height: int
    seed: int | None
    output_format: str = "png"


@dataclass(frozen=True)
class ProviderImageOutput:
    url: str
    width: int
    height: int
    output_format: str
    background: str | None = None


@dataclass(frozen=True)
class ProviderUsage:
    generated_images: int
    input_images: int
    input_tokens: int
    output_tokens: int
    total_tokens: int
    cost_status: str = "UNPRICED"


@dataclass(frozen=True)
class ProviderImageResult:
    provider_request_id: str
    http_status: int
    duration_ms: int
    model: str
    output: ProviderImageOutput
    usage: ProviderUsage


@dataclass(frozen=True)
class DownloadedImage:
    data: bytes
    mime_type: str
    final_url: str
    duration_ms: int


class MediaProviderError(Exception):
    def __init__(
        self,
        classification: str,
        code: str,
        message: str,
        *,
        retryable: bool = False,
        submission_possible: bool = False,
        http_status: int | None = None,
        request_id: str | None = None,
        duration_ms: int | None = None,
    ) -> None:
        super().__init__(message)
        self.classification = classification
        self.code = code
        self.message = message[:500]
        self.retryable = retryable
        self.submission_possible = submission_possible
        self.http_status = http_status
        self.request_id = request_id
        self.duration_ms = duration_ms


class ImageProviderPort(Protocol):
    provider_key: str
    model_key: str
    endpoint_url: str
    configured: bool
    capabilities: dict[str, object]

    async def generate_image(self, command: ImageGenerationCommand) -> ProviderImageResult: ...


class ImageDownloaderPort(Protocol):
    async def download(self, url: str) -> DownloadedImage: ...
