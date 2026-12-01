"""Finalize batch 4A evidence: restart persistence, negative cases, screenshots, tests."""

from __future__ import annotations

import hashlib
import json
import re
import subprocess
import time
from pathlib import Path
from urllib.error import HTTPError
from urllib.request import Request, urlopen

BASE = "http://127.0.0.1:8000/api/v1"
PROJECT = "5c065cb3-1865-4d5b-883b-ca1eaaaa43c3"
OTHER_PROJECT = "1e519aee-e034-4784-88a3-3b2fcf9967c5"
OUT = Path(__file__).resolve().parent
SECRET_PATTERNS = [
    re.compile(r"sk-[A-Za-z0-9]{8,}"),
    re.compile(r"Bearer\s+[A-Za-z0-9._-]{8,}"),
    re.compile(r"(?i)(api[_-]?key|secret|token)\s*[:=]\s*[\"']?[A-Za-z0-9._-]{12,}"),
]


def call(method: str, path: str, body: dict | None = None, headers: dict | None = None):
    data = json.dumps(body).encode() if body is not None else None
    request = Request(
        BASE + path,
        data=data,
        method=method,
        headers={"Accept": "application/json", "Content-Type": "application/json", **(headers or {})},
    )
    try:
        with urlopen(request, timeout=60) as response:
            return response.status, json.loads(response.read().decode("utf-8"))
    except HTTPError as error:
        return error.code, json.loads(error.read().decode("utf-8"))


def scrub(text: str) -> str:
    for pattern in SECRET_PATTERNS:
        text = pattern.sub("[REDACTED]", text)
    return text


def main() -> None:
    evidence: dict[str, object] = {}
    # 1. Cross-project business id rejection
    status, body = call(
        "POST",
        f"/projects/{OTHER_PROJECT}/text-generation/drafts/generate",
        {
            "task_type": "EPISODE_OUTLINE",
            "target_type": "EPISODE",
            "target_id": "00000000-0000-0000-0000-000000000000",
            "goal": "跨项目业务 ID 应被拒绝",
        },
        {"Idempotency-Key": "final-cross-project-001"},
    )
    evidence["cross_project_generate"] = {"status": status, "code": body.get("error", {}).get("code")}
    status, body = call("GET", f"/projects/{PROJECT}/text-generation/drafts")
    drafts = body["items"]
    story_draft = next(
        item for item in drafts if item["task_type"] == "STORY_DIRECTION_CARD" and item["status"] == "ACCEPTED"
    )
    status, body = call(
        "POST",
        f"/projects/{OTHER_PROJECT}/text-generation/drafts/{story_draft['id']}/accept",
        {},
    )
    evidence["cross_project_accept"] = {"status": status, "code": body.get("error", {}).get("code")}

    # 2. Idempotent accept: repeat should not create another version
    status, body = call(
        "POST",
        f"/projects/{PROJECT}/text-generation/drafts/{story_draft['id']}/accept",
        {"expected_revision_no": story_draft["current_revision_no"]},
    )
    evidence["repeat_accept"] = {
        "status": status,
        "already_applied": body.get("already_applied"),
        "version_id": body.get("accepted_version_id"),
    }
    status, versions = call("GET", f"/projects/{PROJECT}/story-bible/versions")
    evidence["story_bible_versions"] = len(versions) if isinstance(versions, list) else versions

    # 3. Preview-only accept gate (fresh draft so it is not previously rejected)
    status, body = call(
        "POST",
        f"/projects/{PROJECT}/text-generation/drafts/generate",
        {
            "task_type": "CONTINUITY_CHECK",
            "target_type": "EPISODE",
            "target_id": "03505c34-ab85-4bea-847a-da977118e52b",
            "goal": "批次验收：检查第一集连贯性，仅预览不写正式版本",
        },
        {"Idempotency-Key": "final-preview-gate-001"},
    )
    storyboard_draft = body
    if status == 201:
        status, body = call(
            "POST",
            f"/projects/{PROJECT}/text-generation/drafts/{storyboard_draft['id']}/accept",
            {},
        )
        evidence["preview_only_accept"] = {
            "status": status,
            "code": body.get("error", {}).get("code"),
        }

    # 4. Restart recovery: restart backend, then re-read drafts
    status, before_restart = call("GET", f"/projects/{PROJECT}/text-generation/drafts")
    repo_root = Path(r"D:\AI短剧平台")
    subprocess.run(
        ["docker", "compose", "restart", "backend"],
        cwd=str(repo_root),
        check=True,
        capture_output=True,
    )
    ready = False
    for _ in range(30):
        time.sleep(2)
        try:
            status, _body = call("GET", "/health/ready")
            ready = status == 200
        except Exception:
            ready = False
        if ready:
            break
    status, after = call("GET", f"/projects/{PROJECT}/text-generation/drafts")
    restored = {
        item["id"]: {
            "status": item["status"],
            "current_revision_no": item["current_revision_no"],
            "accepted_version_id": item["accepted_version_id"],
            "input_tokens": item["revision"]["input_tokens"],
            "duration_ms": item["revision"]["duration_ms"],
            "diff_present": bool(item["revision"]["diff_vs_previous"]),
        }
        for item in after["items"]
    }
    before_ids = {item["id"] for item in before_restart["items"]}
    evidence["restart_recovery"] = {
        "ready": ready,
        "status": status,
        "total_before": before_restart["total"],
        "total_after": after["total"],
        "same_ids": before_ids == set(restored),
        "lost_ids": sorted(str(i) for i in before_ids - set(restored)),
        "new_ids": sorted(str(i) for i in set(restored) - before_ids),
        "accepted_story_draft": restored.get(story_draft["id"]),
    }

    # 5. Screenshot pixel verification
    screens: list[dict[str, object]] = []
    for path in sorted(OUT.glob("*.png")):
        if path.name.startswith("_"):
            continue
        raw = path.read_bytes()
        width = int.from_bytes(raw[16:20], "big")
        height = int.from_bytes(raw[20:24], "big")
        screens.append(
            {
                "name": path.name,
                "bytes": len(raw),
                "sha256": hashlib.sha256(raw).hexdigest(),
                "width": width,
                "height": height,
            }
        )
    evidence["screenshots"] = screens
    expected = {
        "loading-1440x900.png": (1440, 900),
        "story-candidate-1440x900.png": (1440, 900),
        "story-edited-diff-1440x900.png": (1440, 900),
        "story-accepted-1440x900.png": (1440, 900),
        "controlled-error-1440x900.png": (1440, 900),
        "stage-assets-1440x900.png": (1440, 900),
        "stage-episodes-1440x900.png": (1440, 900),
        "reject-1440x900.png": (1440, 900),
        "refresh-recovery-1440x900.png": (1440, 900),
        "story-candidate-768x1024.png": (768, 1024),
        "story-candidate-390x844.png": (390, 844),
    }
    evidence["pixel_verification"] = {
        name: {
            "expected": size,
            "actual": (next((s["width"], s["height"]) for s in screens if s["name"] == name), None),
            "ok": any(
                s["name"] == name and (s["width"], s["height"]) == size for s in screens
            ),
        }
        for name, size in expected.items()
    }
    evidence["unique_hashes"] = len({s["sha256"] for s in screens}) == len(screens)

    text = scrub(json.dumps(evidence, ensure_ascii=False, indent=2))
    (OUT / "finalize-evidence.json").write_text(text, encoding="utf-8")
    print(json.dumps(evidence, ensure_ascii=False)[:1800])


if __name__ == "__main__":
    main()
