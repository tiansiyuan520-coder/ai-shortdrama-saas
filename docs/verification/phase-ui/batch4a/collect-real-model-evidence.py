"""Collect sanitized real-model evidence for batch 4A from the running API."""

from __future__ import annotations

import json
import re
from pathlib import Path
from urllib.request import Request, urlopen

BASE = "http://127.0.0.1:8000/api/v1"
PROJECT = "5c065cb3-1865-4d5b-883b-ca1eaaaa43c3"
OUT = Path(__file__).resolve().parent

SECRET_PATTERNS = [
    re.compile(r"sk-[A-Za-z0-9]{8,}"),
    re.compile(r"Bearer\s+[A-Za-z0-9._-]{8,}"),
    re.compile(r"(?i)(api[_-]?key|secret|token)\s*[:=]\s*[\"']?[A-Za-z0-9._-]{12,}"),
]


def get(path: str) -> object:
    with urlopen(Request(BASE + path, headers={"Accept": "application/json"}), timeout=30) as r:
        return json.loads(r.read().decode("utf-8"))


def scrub(text: str) -> str:
    for pattern in SECRET_PATTERNS:
        text = pattern.sub("[REDACTED]", text)
    return text


def main() -> None:
    drafts = get(f"/projects/{PROJECT}/text-generation/drafts")
    story_versions = get(f"/projects/{PROJECT}/story-bible/versions")
    episodes = get(f"/projects/{PROJECT}/episodes")
    episode_rows = episodes["items"]
    bible_items = get(f"/projects/{PROJECT}/character-bibles").get("items", [])
    outlines = []
    for episode in episode_rows:
        outlines.append(
            {
                "episode_id": episode["id"],
                "episode_no": episode["episode_no"],
                "versions": get(f"/episodes/{episode['id']}/outline/versions?project_id={PROJECT}"),
            }
        )
    scripts = get(f"/projects/{PROJECT}/scripts")["items"]
    revisions = []
    for script in scripts:
        revisions.append(
            {
                "script_id": script["id"],
                "current_revision": script["current_revision"],
                "revisions": get(f"/scripts/{script['id']}/revisions"),
            }
        )
    character_bibles = []
    for bible in bible_items:
        character_bibles.append(
            {
                "character_bible_id": bible["id"],
                "versions": get(
                    f"/character-bibles/{bible['id']}/versions?project_id={PROJECT}"
                ),
            }
        )

    model_rows = []
    for item in drafts["items"]:
        model_rows.append(
            {
                "draft_id": item["id"],
                "task_type": item["task_type"],
                "status": item["status"],
                "current_revision_no": item["current_revision_no"],
                "accepted_version_id": item["accepted_version_id"],
                "accepted_version_type": item["accepted_version_type"],
                "profile": item["revision"]["task_profile"],
                "origin": item["revision"]["origin"],
                "model": item["revision"]["model_name"],
                "provider": item["revision"]["provider"],
                "input_tokens": item["revision"]["input_tokens"],
                "output_tokens": item["revision"]["output_tokens"],
                "duration_ms": item["revision"]["duration_ms"],
                "diff_present": bool(item["revision"]["diff_vs_previous"]),
                "has_structured_payload": bool(item["revision"]["structured_payload"]),
                "created_at": item["created_at"],
            }
        )

    evidence = {
        "project_id": PROJECT,
        "purpose": "batch 4A real DeepSeek text generation closure (temporary project)",
        "credentials": "server-side only; no key, base url or model name transferred from client",
        "draft_count": drafts["total"],
        "model_rows": model_rows,
        "story_bible_version_count": len(story_versions),
        "story_bible_theme": story_versions[0]["theme"] if story_versions else None,
        "outline_versions": [
            {
                "episode_id": row["episode_id"],
                "episode_no": row["episode_no"],
                "versions": [
                    {
                        "version_no": version["version_no"],
                        "title": version["title"],
                        "target_duration_seconds": version["target_duration_seconds"],
                        "created_at": version["created_at"],
                    }
                    for version in row["versions"]
                ],
            }
            for row in outlines
        ],
        "script_revisions": [
            {
                "script_id": row["script_id"],
                "current_revision": row["current_revision"],
                "versions": [
                    {
                        "version_no": revision["version_no"],
                        "note": revision["note"],
                        "chars": len(revision["content"]),
                        "head": revision["content"][:80],
                    }
                    for revision in row["revisions"]
                ],
            }
            for row in revisions
        ],
        "character_bible_versions": [
            {
                "character_bible_id": row["character_bible_id"],
                "versions": [
                    {
                        "version_no": version["version_no"],
                        "role_function": version["role_function"][:60],
                    }
                    for version in row["versions"]
                ],
            }
            for row in character_bibles
        ],
    }
    text = scrub(json.dumps(evidence, ensure_ascii=False, indent=2))
    (OUT / "real-model-evidence.json").write_text(text, encoding="utf-8")
    print("drafts", drafts["total"], "story_versions", len(story_versions))
    print("script revisions", sum(len(row["versions"]) for row in evidence["script_revisions"]))
    print("character bible versions", sum(len(row["versions"]) for row in evidence["character_bible_versions"]))


if __name__ == "__main__":
    main()
