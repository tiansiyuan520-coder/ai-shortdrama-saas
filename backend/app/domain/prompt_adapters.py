from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class PromptAdapter:
    adapter_key: str
    adapter_version: int
    production_type: str
    generation_purpose: str
    supported_purposes: tuple[str, ...]
    capability_snapshot: dict[str, object]

    def map_structure(
        self,
        *,
        prompt_version_id: str,
        target_id: str,
        generation_task_ref: str | None,
    ) -> dict[str, object]:
        return {
            "adapter_key": self.adapter_key,
            "adapter_version": self.adapter_version,
            "production_type": self.production_type,
            "generation_purpose": self.generation_purpose,
            "prompt_version_id": prompt_version_id,
            "target_id": target_id,
            "generation_task_ref": generation_task_ref,
            "capability": self.capability_snapshot,
            "media_generation": False,
        }


PROMPT_ADAPTERS: dict[tuple[str, int], PromptAdapter] = {
    ("live-action-image-v1", 1): PromptAdapter(
        "live-action-image-v1",
        1,
        "LIVE_ACTION",
        "IMAGE",
        ("IMAGE", "VIDEO"),
        {"image": False, "video": False, "text_structure": True, "provider_called": False},
    ),
    ("anime-2d-image-v1", 1): PromptAdapter(
        "anime-2d-image-v1",
        1,
        "ANIME_2D",
        "IMAGE",
        ("IMAGE", "ANIMATION"),
        {"image": False, "animation": False, "text_structure": True, "provider_called": False},
    ),
    ("motion-comic-panel-v1", 1): PromptAdapter(
        "motion-comic-panel-v1",
        1,
        "MOTION_COMIC",
        "PANEL_IMAGE",
        ("PANEL_IMAGE", "PANEL_ANIMATION"),
        {
            "panel_image": False,
            "panel_animation": False,
            "text_structure": True,
            "provider_called": False,
        },
    ),
}


def resolve_prompt_adapter(
    adapter_key: str,
    adapter_version: int,
    production_type: str,
    generation_purpose: str,
) -> PromptAdapter:
    adapter = PROMPT_ADAPTERS.get((adapter_key, adapter_version))
    if adapter is None:
        raise ValueError("PROMPT_ADAPTER_NOT_REGISTERED")
    if production_type == "ANIME_3D":
        raise ValueError("CAPABILITY_UNAVAILABLE")
    if adapter.production_type != production_type:
        raise ValueError("PROMPT_ADAPTER_TYPE_MISMATCH")
    if generation_purpose not in adapter.supported_purposes:
        raise ValueError("PROMPT_ADAPTER_PURPOSE_UNSUPPORTED")
    return adapter
