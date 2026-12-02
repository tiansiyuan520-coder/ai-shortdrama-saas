# ruff: noqa: E501
from __future__ import annotations

import asyncio
import base64
import json
import os
import shutil
import struct
import subprocess
import tempfile
import time
import zlib
from hashlib import sha256
from pathlib import Path
from typing import Any
from uuid import uuid4

import httpx
import websockets
from sqlalchemy import text
from sqlalchemy.ext.asyncio import create_async_engine

ROOT = Path(__file__).resolve().parents[3]
BACKEND = ROOT / "backend"
FRONTEND = ROOT / "frontend"
EVIDENCE = Path(__file__).resolve().parent
API_BASE = "http://127.0.0.1:8001/api/v1"
APP_BASE = "http://127.0.0.1:5175"
CHROME = Path(r"C:\Program Files\Google\Chrome\Application\chrome.exe")


def png_bytes(width: int = 32, height: int = 32) -> bytes:
    rows = b"".join(b"\x00" + (b"\x9d\x57\x43\xff" * width) for _ in range(height))

    def chunk(kind: bytes, data: bytes) -> bytes:
        return (
            struct.pack(">I", len(data))
            + kind
            + data
            + struct.pack(">I", zlib.crc32(kind + data) & 0xFFFFFFFF)
        )

    return (
        b"\x89PNG\r\n\x1a\n"
        + chunk(b"IHDR", struct.pack(">IIBBBBB", width, height, 8, 6, 0, 0, 0))
        + chunk(b"IDAT", zlib.compress(rows, 9))
        + chunk(b"IEND", b"")
    )


def wait_http(url: str, timeout: float = 45.0) -> None:
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        try:
            response = httpx.get(url, timeout=2)
            if response.status_code < 500:
                return
        except Exception:
            pass
        time.sleep(0.3)
    raise RuntimeError(f"service did not become ready: {url}")


def png_dimensions(path: Path) -> tuple[int, int]:
    data = path.read_bytes()
    if not data.startswith(b"\x89PNG\r\n\x1a\n"):
        raise ValueError("not a PNG")
    return struct.unpack(">II", data[16:24])


def process_env() -> dict[str, str]:
    env = os.environ.copy()
    env.update(
        {
            "APP_ENV": "test",
            "MEDIA_PROVIDER": "",
            "ARK_API_KEY": "",
            "ARK_IMAGE_MODEL": "",
            "ARK_API_BASE_URL": "",
            "DASHSCOPE_API_KEY": "",
            "DASHSCOPE_API_BASE_URL": "",
            "BFL_API_KEY": "",
            "BFL_API_BASE_URL": "",
            "TENCENTCLOUD_SECRET_ID": "",
            "TENCENTCLOUD_SECRET_KEY": "",
            "TENCENT_AIART_API_BASE_URL": "",
            "OPENAI_API_KEY": "",
            "DEEPSEEK_API_KEY": "",
            "ENABLE_DEV_SIMULATED_VIDEO": "true",
            "SIMULATED_VIDEO_DELAY_MS": "300",
            "SIMULATED_VIDEO_TASK_TIMEOUT_SECONDS": "60",
            "PRODUCTION_WORKER_POLL_SECONDS": "0.2",
            "AGENT_WORKER_POLL_SECONDS": "0.4",
            "MEDIA_ROOT": str(EVIDENCE / "browser-media"),
            "API_CORS_ORIGINS": "http://127.0.0.1:5175,http://localhost:5175",
        }
    )
    return env


def start_process(
    command: list[str],
    *,
    cwd: Path,
    env: dict[str, str],
    log_path: Path | None = None,
) -> subprocess.Popen[bytes]:
    stream = open(log_path, "w", encoding="utf-8") if log_path else subprocess.DEVNULL
    return subprocess.Popen(
        command,
        cwd=cwd,
        env=env,
        stdout=stream,
        stderr=subprocess.STDOUT,
        creationflags=subprocess.CREATE_NEW_PROCESS_GROUP if os.name == "nt" else 0,
    )


def stop_process(process: subprocess.Popen[bytes] | None) -> None:
    if process is None or process.poll() is not None:
        return
    if os.name == "nt":
        subprocess.run(
            ["taskkill", "/PID", str(process.pid), "/T", "/F"],
            check=False,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
        )
        try:
            process.wait(timeout=10)
        except subprocess.TimeoutExpired:
            pass
        return
    process.terminate()
    try:
        process.wait(timeout=10)
    except subprocess.TimeoutExpired:
        process.kill()
        process.wait(timeout=5)


def seed(client: httpx.Client) -> dict[str, Any]:
    project = client.post(
        f"{API_BASE}/projects",
        json={
            "name": f"1B画布媒体验收-{uuid4().hex[:6]}",
            "content_mode": "drama",
            "production_type": "LIVE_ACTION",
            "planned_episode_count": 1,
        },
    )
    project.raise_for_status()
    project_id = project.json()["id"]

    script = client.post(
        f"{API_BASE}/projects/{project_id}/scripts",
        json={"title": "第1B主剧本", "description": "画布媒体生成", "content": "雨夜旧仓库。"},
    )
    script.raise_for_status()
    script_id = script.json()["id"]
    episode = client.post(
        f"{API_BASE}/projects/{project_id}/episodes",
        json={
            "script_id": script_id,
            "title": "雨夜仓库",
            "summary": "第1集",
            "content": "林夏进入旧仓库。",
        },
    )
    episode.raise_for_status()
    episode_id = episode.json()["id"]
    character = client.post(
        f"{API_BASE}/projects/{project_id}/assets",
        json={"asset_type": "character", "name": "林夏", "summary": "女刑警"},
    )
    character.raise_for_status()
    character_id = character.json()["id"]
    scene = client.post(
        f"{API_BASE}/projects/{project_id}/scenes",
        json={"episode_id": episode_id, "name": "旧仓库"},
    )
    scene.raise_for_status()
    scene_id = scene.json()["id"]
    shot = client.post(
        f"{API_BASE}/projects/{project_id}/shots",
        json={"episode_id": episode_id, "scene_id": scene_id, "name": "镜头03"},
    )
    shot.raise_for_status()
    shot_id = shot.json()["id"]
    shot_version = client.post(
        f"{API_BASE}/projects/{project_id}/shots/{shot_id}/versions",
        json={
            "visual_action": "林夏推开铁门，雨声倾盆",
            "shot_size": "CLOSE_UP",
            "action_source_note": "第1B主剧本雨夜旧仓库",
        },
    )
    shot_version.raise_for_status()
    shot_version_id = shot_version.json()["id"]
    activate = client.post(
        f"{API_BASE}/projects/{project_id}/shots/{shot_id}/versions/{shot_version_id}/activate",
        json={"base_revision": 1, "expected_current_version_id": None},
    )
    activate.raise_for_status()
    storyboard = client.post(
        f"{API_BASE}/projects/{project_id}/storyboards",
        json={"episode_id": episode_id, "name": "分镜板A"},
    )
    storyboard.raise_for_status()
    storyboard_id = storyboard.json()["id"]
    storyboard_version = client.post(
        f"{API_BASE}/projects/{project_id}/storyboards/{storyboard_id}/versions",
        json={
            "title": "分镜板A",
            "summary": "雨夜旧仓库镜头编排",
            "panels": [],
            "make_current": True,
            "base_revision": 1,
            "expected_current_version_id": None,
        },
    )
    storyboard_version.raise_for_status()
    storyboard_version_id = storyboard_version.json()["id"]
    media = client.post(
        f"{API_BASE}/projects/{project_id}/media",
        files={"file": ("雨夜参考.png", png_bytes(), "image/png")},
        data={"display_name": "雨夜参考.png"},
    )
    media.raise_for_status()
    media_id = media.json()["id"]
    workflow = client.post(
        f"{API_BASE}/projects/{project_id}/workflows",
        json={"name": "主创作画布", "description": "1B画布媒体验收"},
    )
    workflow.raise_for_status()
    workflow_id = workflow.json()["id"]
    shot_node_id = str(uuid4())
    storyboard_node_id = str(uuid4())
    save = client.put(
        f"{API_BASE}/workflows/{workflow_id}/canvas",
        json={
            "base_revision": 1,
            "client_sequence": 1,
            "idempotency_key": f"seed-{uuid4().hex[:16]}",
            "viewport": {"x": 0, "y": 0, "zoom": 0.86},
            "nodes": [
                {
                    "id": shot_node_id,
                    "node_type_id": "business.shot",
                    "node_type_version": 1,
                    "name": "镜头03",
                    "position": {"x": 80, "y": 120},
                    "width": 260,
                    "height": 140,
                    "z_index": 0,
                    "parent_node_id": None,
                    "business_ref": {"kind": "shot", "id": shot_id},
                },
                {
                    "id": storyboard_node_id,
                    "node_type_id": "business.storyboard",
                    "node_type_version": 1,
                    "name": "分镜板A",
                    "position": {"x": 80, "y": 340},
                    "width": 260,
                    "height": 140,
                    "z_index": 1,
                    "parent_node_id": None,
                    "business_ref": {"kind": "storyboard", "id": storyboard_id},
                },
            ],
            "node_configs": [
                {"node_id": shot_node_id, "parameters": {}, "schema_version": 1},
                {"node_id": storyboard_node_id, "parameters": {}, "schema_version": 1},
            ],
            "edges": [],
        },
    )
    save.raise_for_status()
    return {
        "project_id": project_id,
        "episode_id": episode_id,
        "script_id": script_id,
        "character_id": character_id,
        "scene_id": scene_id,
        "shot_id": shot_id,
        "shot_version_id": shot_version_id,
        "storyboard_id": storyboard_id,
        "storyboard_version_id": storyboard_version_id,
        "media_id": media_id,
        "workflow_id": workflow_id,
        "shot_node_id": shot_node_id,
        "storyboard_node_id": storyboard_node_id,
    }


async def prepare_simulated_video_test_fixture() -> None:
    database_name = os.environ.get("PYTEST_BROWSER_DATABASE_NAME", "")
    database_url = os.environ.get("DATABASE_URL", "")
    if not database_name.endswith("_test") or database_name not in database_url:
        raise RuntimeError("browser acceptance requires a dedicated *_test PostgreSQL database")
    engine = create_async_engine(database_url)
    try:
        async with engine.begin() as connection:
            result = await connection.execute(
                text(
                    """
                    UPDATE media_provider_models
                    SET verification_status = 'VERIFIED'
                    WHERE provider_key = 'simulated_video'
                      AND model_key = 'simulated-video-v1'
                    """
                )
            )
            if result.rowcount != 1:
                raise AssertionError("simulated video test fixture row is missing")
    finally:
        await engine.dispose()


class CDP:
    def __init__(self, websocket: Any) -> None:
        self.websocket = websocket
        self.next_id = 0
        self.errors: list[str] = []
        self.console_errors: list[str] = []
        self.ignored_console_events: list[str] = []
        self.request_failures: list[str] = []

    async def call(self, method: str, params: dict[str, Any] | None = None) -> dict[str, Any]:
        self.next_id += 1
        current = self.next_id
        await self.websocket.send(
            json.dumps({"id": current, "method": method, "params": params or {}})
        )
        while True:
            message = json.loads(await self.websocket.recv())
            if message.get("id") == current:
                if "error" in message:
                    raise RuntimeError(f"CDP {method} failed: {message['error']}")
                return message.get("result", {})
            await self._record_event(message)

    async def _record_event(self, message: dict[str, Any]) -> None:
        method = message.get("method")
        params = message.get("params", {})
        if method == "Runtime.exceptionThrown":
            self.errors.append(
                str(params.get("exceptionDetails", {}).get("text") or "Runtime exception")
            )
        if method == "Log.entryAdded":
            entry = params.get("entry", {})
            if entry.get("level") == "error":
                text = str(entry.get("text") or "Browser log error")
                if "beforeunload" in text and "never had a user gesture" in text:
                    self.ignored_console_events.append(text)
                else:
                    self.console_errors.append(text)
        if method == "Runtime.consoleAPICalled" and params.get("type") == "error":
            args = params.get("args", [])
            text = (
                " ".join(str(item.get("value") or item.get("description") or "") for item in args)
            )
            if "beforeunload" in text and "never had a user gesture" in text:
                self.ignored_console_events.append(text)
            else:
                self.console_errors.append(text)
        if method == "Network.loadingFailed" and not params.get("canceled"):
            self.request_failures.append(str(params.get("errorText") or "request failed"))

    async def evaluate(self, expression: str) -> Any:
        result = await self.call(
            "Runtime.evaluate",
            {
                "expression": expression,
                "awaitPromise": True,
                "returnByValue": True,
            },
        )
        if result.get("exceptionDetails"):
            raise RuntimeError(str(result["exceptionDetails"]))
        return result.get("result", {}).get("value")

    async def wait_for(self, expression: str, timeout: float = 30.0) -> Any:
        deadline = time.monotonic() + timeout
        while time.monotonic() < deadline:
            value = await self.evaluate(expression)
            if value:
                return value
            await asyncio.sleep(0.25)
        raise TimeoutError(f"browser condition timeout: {expression[:200]}")

    async def screenshot(self, name: str) -> dict[str, Any]:
        data = await self.call(
            "Page.captureScreenshot",
            {"format": "png", "captureBeyondViewport": False, "fromSurface": True},
        )
        path = EVIDENCE / name
        path.write_bytes(base64.b64decode(data["data"]))
        width, height = png_dimensions(path)
        payload = path.read_bytes()
        return {
            "name": name,
            "path": str(path),
            "width": width,
            "height": height,
            "bytes": len(payload),
            "sha256": sha256(payload).hexdigest(),
        }

    async def set_viewport(self, width: int, height: int) -> None:
        await self.call(
            "Emulation.setDeviceMetricsOverride",
            {
                "width": width,
                "height": height,
                "deviceScaleFactor": 1,
                "mobile": False,
            },
        )
        await asyncio.sleep(0.25)


async def click_text(cdp: CDP, text: str, root: str = "document") -> bool:
    expression = f"""
(() => {{
  const root = {root};
  const nodes = [...root.querySelectorAll('button, a')];
  const target = nodes.find((node) => node.textContent.trim().includes({json.dumps(text)}));
  if (!target) return false;
  target.scrollIntoView({{block:'center', inline:'center'}});
  target.click();
  return true;
}})()
"""
    return bool(await cdp.evaluate(expression))


async def set_input(cdp: CDP, selector: str, value: str) -> None:
    await cdp.evaluate(
        f"""
(() => {{
  const input = document.querySelector({json.dumps(selector)});
  if (!input) throw new Error('input not found: {selector}');
  const prototype = input.tagName === 'TEXTAREA'
    ? HTMLTextAreaElement.prototype
    : HTMLInputElement.prototype;
  Object.getOwnPropertyDescriptor(prototype, 'value').set.call(input, {json.dumps(value)});
  input.dispatchEvent(new Event('input', {{bubbles:true}}));
  input.dispatchEvent(new Event('change', {{bubbles:true}}));
}})()
"""
    )


async def scroll_selector_into_view(cdp: CDP, selector: str) -> None:
    await cdp.evaluate(
        f"""
(() => {{
  const element = document.querySelector({json.dumps(selector)});
  if (!element) throw new Error('scroll target not found: {selector}');
  element.scrollIntoView({{block: 'center', inline: 'nearest'}});
}})()
"""
    )
    await asyncio.sleep(0.3)


async def open_generation(cdp: CDP, shot_node_id: str, media_type: str) -> None:
    await cdp.wait_for(
        f"Boolean(document.querySelector('[data-node-id={json.dumps(shot_node_id)}]'))"
    )
    await cdp.evaluate(
        f"document.querySelector('[data-node-id={json.dumps(shot_node_id)}]').click()"
    )
    await cdp.wait_for(
        "Boolean(document.querySelector('[data-testid=canvas-node-generation-entry]'))"
    )
    if not await cdp.evaluate(
        "Boolean(document.querySelector('[data-testid=canvas-node-generation-panel]'))"
    ):
        await cdp.evaluate(
            "document.querySelector('[data-testid=canvas-node-generation-entry]').click()"
        )
    await cdp.wait_for(
        "Boolean(document.querySelector('[data-testid=canvas-node-generation-panel]'))"
    )
    if media_type == "VIDEO":
        await cdp.wait_for(
            "(() => [...document.querySelectorAll('button')].some(b => b.textContent.includes('视频生成')))()"
        )
        await click_text(
            cdp, "视频生成", "document.querySelector('[data-testid=canvas-node-generation-panel]')"
        )
        await cdp.wait_for(
            "Boolean(document.querySelector('.context-video-panel:not([style*=\"display: none\"])'))"
        )


async def page_metrics(cdp: CDP) -> dict[str, Any]:
    return await cdp.evaluate(
        """
(() => {
  const visible = (el) => {
    const style = getComputedStyle(el);
    return style.display !== 'none' && style.visibility !== 'hidden' && el.getClientRects().length > 0;
  };
  const rect = (selector) => {
    const el = document.querySelector(selector);
    if (!el) return null;
    const r = el.getBoundingClientRect();
    return {left:r.left, top:r.top, right:r.right, bottom:r.bottom, width:r.width, height:r.height};
  };
  const widthPair = (selector) => {
    const el = document.querySelector(selector);
    return el ? {clientWidth: el.clientWidth, scrollWidth: el.scrollWidth} : null;
  };
  const inspector = document.querySelector('[data-testid=canvas-inspector-host]');
  const auditElements = inspector ? [...inspector.querySelectorAll('*'), inspector] : [];
  const internalOverflow = auditElements
    .filter((el) => visible(el))
    .filter((el) => el.scrollWidth > el.clientWidth + 1)
    .slice(0, 40)
    .map((el) => ({
      tag: el.tagName.toLowerCase(),
      testId: el.getAttribute('data-testid') || '',
      className: typeof el.className === 'string' ? el.className : '',
      clientWidth: el.clientWidth,
      scrollWidth: el.scrollWidth,
      text: (el.textContent || '').trim().slice(0, 80),
    }));
  const launcher = document.querySelector('[data-testid=canvas-agent-launcher]');
  return {
    innerWidth: window.innerWidth,
    innerHeight: window.innerHeight,
    clientWidth: document.documentElement.clientWidth,
    clientHeight: document.documentElement.clientHeight,
    scrollWidth: document.documentElement.scrollWidth,
    scrollHeight: document.documentElement.scrollHeight,
    horizontalOverflow: document.documentElement.scrollWidth > document.documentElement.clientWidth,
    verticalOverflow: document.documentElement.scrollHeight > document.documentElement.clientHeight,
    shell: rect('[data-testid=canvas-shell]'),
    inspector: rect('[data-testid=canvas-inspector-host]'),
    generation: rect('[data-testid=canvas-node-generation-panel]'),
    composer: rect('[data-testid=canvas-agent-composer]'),
    launcherDisplay: launcher ? getComputedStyle(launcher).display : null,
    internalWidths: {
      inspector: widthPair('[data-testid=canvas-inspector-host]'),
      generation: widthPair('[data-testid=canvas-node-generation-panel]'),
      videoPanel: widthPair('.context-video-panel'),
      videoJobs: widthPair('.context-video-panel__jobs'),
      videoJobList: widthPair('.video-job-list'),
      videoJobCard: widthPair('.video-job-card'),
    },
    internalOverflow,
    pageErrors: [],
  };
})()
"""
    )


async def run_browser(data: dict[str, Any], cdp_port: int) -> dict[str, Any]:
    page = requests_new_page(cdp_port)
    async with websockets.connect(
        page["webSocketDebuggerUrl"], max_size=100 * 1024 * 1024
    ) as websocket:
        cdp = CDP(websocket)
        await cdp.call("Page.enable")
        await cdp.call("Runtime.enable")
        await cdp.call("Log.enable")
        await cdp.call("Network.enable")
        await cdp.set_viewport(1440, 900)
        await cdp.call(
            "Page.navigate",
            {"url": f"{APP_BASE}/projects/{data['project_id']}/workflows/{data['workflow_id']}"},
        )
        await cdp.wait_for("document.readyState === 'complete'")
        await cdp.wait_for("Boolean(document.querySelector('[data-testid=canvas-shell]'))", 45)

        await open_generation(cdp, data["shot_node_id"], "IMAGE")
        await cdp.wait_for(
            "document.querySelector('[data-testid=canvas-node-generation-panel]').textContent.includes('当前项目没有可用的已验证图片模型')"
        )
        image_capability = httpx.get(
            f"{API_BASE}/projects/{data['project_id']}/media/context-image-generation/capability"
        )
        image_capability.raise_for_status()
        image_capability_data = image_capability.json()
        if image_capability_data.get("default_model_id") is not None:
            raise AssertionError("image Provider credentials leaked into browser test environment")
        if any(model.get("available") for model in image_capability_data.get("models", [])):
            raise AssertionError("image fail-closed test unexpectedly found an available model")
        await asyncio.sleep(1)
        image_text = await cdp.evaluate(
            "document.querySelector('[data-testid=canvas-node-generation-panel]').textContent"
        )
        if "图片模型不可用" not in image_text or "暂无可用模型" not in image_text:
            raise AssertionError("image provider fail-closed copy missing")
        available_badges = await cdp.evaluate(
            "document.querySelectorAll('.context-image-panel .ui-badge--success').length"
        )
        if available_badges != 0:
            raise AssertionError("image fail-closed panel contains a green available-model badge")
        image_status_badges = await cdp.evaluate(
            "(() => [...document.querySelectorAll('.context-image-panel [aria-label=\"服务端图片模型状态\"] .ui-badge')].map((el) => ({text: el.textContent.trim(), className: el.className})))()"
        )
        if any("ui-badge--success" in badge["className"] for badge in image_status_badges):
            raise AssertionError("image fail-closed model catalog contains a green badge")
        if any("warning" in badge["className"] for badge in image_status_badges):
            raise AssertionError("image fail-closed model catalog uses a warning tone")
        image_shot = await cdp.screenshot("1b-1440-image-fail-closed.png")
        desktop_image_metrics = await page_metrics(cdp)

        await cdp.set_viewport(768, 1024)
        if not await click_text(
            cdp, "展开高级参数", "document.querySelector('.context-image-panel')"
        ):
            raise AssertionError("image model catalog toggle missing at tablet width")
        await cdp.wait_for("Boolean(document.querySelector('.context-image-panel .model-catalog'))")
        image_status_badges = await cdp.evaluate(
            "(() => [...document.querySelectorAll('.context-image-panel .model-catalog .ui-badge')].map((el) => ({text: el.textContent.trim(), className: el.className})))()"
        )
        if len(image_status_badges) < 3:
            raise AssertionError("image fail-closed catalog did not render every server model")
        if any("ui-badge--success" in badge["className"] for badge in image_status_badges):
            raise AssertionError("image fail-closed catalog contains a green badge")
        if any("warning" in badge["className"] for badge in image_status_badges):
            raise AssertionError("image fail-closed catalog uses a warning tone")
        if any("ui-badge--neutral" not in badge["className"] for badge in image_status_badges):
            raise AssertionError("image fail-closed catalog does not use neutral tones")
        fail_closed_action_disabled = await cdp.evaluate(
            "(() => { const button=[...document.querySelectorAll('.context-image-panel button')].find((item)=>item.textContent.includes('预览并确认')); return Boolean(button && button.disabled); })()"
        )
        if not fail_closed_action_disabled:
            raise AssertionError("image fail-closed state exposes an enabled submission action")
        image_fail_closed_evidence = {
            "provider_request_sent": False,
            "default_model_id": None,
            "available_model_count": 0,
            "green_available_badge_count": 0,
            "warning_badge_count": 0,
            "neutral_model_badges": image_status_badges,
            "confirmation_button_disabled": fail_closed_action_disabled,
        }
        image_tablet_metrics = await page_metrics(cdp)
        image_tablet_shot = await cdp.screenshot("1b-768x1024-image-model-fail-closed.png")
        await cdp.set_viewport(390, 844)
        await scroll_selector_into_view(cdp, ".context-image-panel .model-catalog")
        image_mobile_metrics = await page_metrics(cdp)
        image_mobile_shot = await cdp.screenshot("1b-390x844-image-model-fail-closed.png")
        await cdp.set_viewport(1440, 900)

        await click_text(
            cdp, "视频生成", "document.querySelector('[data-testid=canvas-node-generation-panel]')"
        )
        await cdp.wait_for(
            "document.querySelector('.context-video-panel').textContent.includes('本地模拟视频')"
        )
        video_panel_text = await cdp.evaluate(
            "document.querySelector('.context-video-panel').textContent"
        )
        if "SIMULATED" not in video_panel_text:
            raise AssertionError("video SIMULATED boundary missing")
        await set_input(
            cdp, ".context-video-panel textarea", "雨夜旧仓库镜头缓慢推进，保持人物服装和灯光连续"
        )
        await cdp.wait_for("document.querySelector('textarea').value.length > 8")
        if not await click_text(
            cdp,
            "预览并确认",
            "document.querySelector('[data-testid=canvas-node-generation-panel]')",
        ):
            raise AssertionError("confirmation action missing")
        await cdp.wait_for(
            "Boolean(document.querySelector('[data-testid=context-video-confirmation]'))"
        )
        confirmation = await cdp.evaluate(
            "document.querySelector('[data-testid=context-video-confirmation]').textContent"
        )
        for expected in ("源对象", data["shot_version_id"], "SIMULATED", "费用状态", "锁定风险"):
            if expected not in confirmation:
                raise AssertionError(f"confirmation missing: {expected}")
        confirm_action = await cdp.evaluate(
            "document.querySelector('.context-video-confirm__actions button')?.textContent?.trim()"
        )
        if confirm_action != "确认创建模拟任务":
            raise AssertionError(f"simulation confirmation label is wrong: {confirm_action}")
        confirmation_shot = await cdp.screenshot("1b-1440-confirmation.png")

        await cdp.wait_for(
            "Boolean(document.querySelector('.context-video-confirm__actions button:not(:disabled)'))"
        )
        await cdp.evaluate(
            "document.querySelector('.context-video-confirm__actions button').click()"
        )
        deadline = time.monotonic() + 20
        created_jobs: list[dict[str, Any]] = []
        while time.monotonic() < deadline:
            jobs = httpx.get(
                f"{API_BASE}/projects/{data['project_id']}/media/context-video-generation/jobs"
            )
            jobs.raise_for_status()
            created_jobs = jobs.json()["items"]
            if created_jobs:
                break
            await asyncio.sleep(0.25)
        if not created_jobs:
            button_state = await cdp.evaluate(
                """
(() => ({
  confirmButtonDisabled: document.querySelector('.context-video-confirm__actions button')?.disabled,
  goalValue: document.querySelector('.context-video-panel textarea')?.value,
  panelText: document.querySelector('.context-video-panel')?.textContent,
  confirmText: document.querySelector('[data-testid=context-video-confirmation]')?.textContent,
}))()
"""
            )
            raise AssertionError(f"confirmation did not create Job: {button_state}")
        await cdp.wait_for(
            "(() => [...document.querySelectorAll('.canvas-card')].some(card => card.textContent.includes('制作任务')))()",
            timeout=30,
        )
        if len(created_jobs) != 1:
            raise AssertionError("UI confirmation did not create exactly one Job")
        cancel_job = created_jobs[0]
        if cancel_job["status"] != "QUEUED":
            raise AssertionError("UI-created Job not queued")
        queued_shot = await cdp.screenshot("1b-1440-task-queued.png")

        await open_generation(cdp, data["shot_node_id"], "VIDEO")
        await cdp.wait_for(
            "document.querySelector('.context-video-panel').textContent.includes('已排队')"
        )
        if not await click_text(cdp, "取消", "document.querySelector('.context-video-panel')"):
            raise AssertionError("cancel action missing")
        await cdp.wait_for(
            "document.querySelector('.context-video-panel').textContent.includes('已取消不可重试')"
        )
        cancelled = await cdp.screenshot("1b-1440-cancelled.png")

        await set_input(
            cdp, "[data-testid=canvas-composer-input]", "为当前镜头创建视频任务，等待审批"
        )
        await cdp.evaluate(
            "document.querySelector('[data-testid=canvas-composer-send-btn]').click()"
        )
        await cdp.wait_for(
            "Boolean(document.querySelector('[data-testid=canvas-agent-floating-window]'))"
        )
        await cdp.wait_for(
            "Boolean(document.querySelector('[data-testid=canvas-agent-approval-card]'))",
            timeout=35,
        )
        approval_text = await cdp.evaluate(
            "document.querySelector('[data-testid=canvas-agent-approval-card]').textContent"
        )
        for expected in (
            "本地模拟视频",
            "SIMULATED",
            "费用状态",
            "ProductionTask/MediaGenerationJob",
        ):
            if expected not in approval_text:
                raise AssertionError(f"Agent approval missing: {expected}")
        approval_shot = await cdp.screenshot("1b-1440-agent-approval.png")
        await cdp.evaluate(
            "document.querySelector('[data-testid=canvas-agent-approve-btn]').click()"
        )
        await cdp.wait_for(
            "(() => [...document.querySelectorAll('.canvas-card')].some(card => card.textContent.includes('制作任务')))()",
            timeout=35,
        )
        await cdp.wait_for(
            "Boolean(document.querySelector('[data-testid=canvas-agent-links]'))",
            timeout=35,
        )
        await cdp.wait_for(
            "document.querySelector('[data-testid=canvas-agent-floating-window]').textContent.includes('已创建视频任务')",
            timeout=35,
        )
        completed_text = await cdp.evaluate(
            "document.querySelector('[data-testid=canvas-agent-floating-window]').textContent"
        )
        if "已创建视频任务" not in completed_text or "SIMULATED_NO_CHARGE" not in completed_text:
            raise AssertionError("Agent completion result missing")
        completed_shot = await cdp.screenshot("1b-1440-agent-completed.png")

        session_before = await cdp.evaluate(
            "document.querySelector('[data-testid=canvas-agent-message]')?.textContent || ''"
        )
        await cdp.evaluate("document.querySelector('[data-testid=canvas-agent-close-btn]').click()")
        await cdp.evaluate("document.querySelector('[data-testid=canvas-agent-launcher]').click()")
        await cdp.wait_for(
            f"document.querySelector('[data-testid=canvas-agent-floating-window]').textContent.includes({json.dumps(session_before[:20])})"
        )

        agent_jobs = httpx.get(
            f"{API_BASE}/projects/{data['project_id']}/media/context-video-generation/jobs"
        ).json()["items"]
        active_job = next(item for item in agent_jobs if item["status"] == "QUEUED")
        production = start_process(
            [str(BACKEND / ".venv" / "Scripts" / "python.exe"), "-m", "app.production_worker"],
            cwd=BACKEND,
            env=process_env(),
            log_path=EVIDENCE / "production-worker-browser.log",
        )
        try:
            deadline = time.monotonic() + 30
            while time.monotonic() < deadline:
                detail = httpx.get(
                    f"{API_BASE}/projects/{data['project_id']}"
                    f"/media/context-video-generation/jobs/{active_job['id']}"
                ).json()
                if detail["status"] in {"SIMULATED_SUCCEEDED", "FAILED", "TIMED_OUT"}:
                    break
                time.sleep(0.3)
            if detail["status"] != "SIMULATED_SUCCEEDED":
                raise AssertionError(f"simulated production did not succeed: {detail}")

            await cdp.evaluate(
                "document.querySelector('[data-testid=canvas-agent-close-btn]').click()"
            )
            await open_generation(cdp, data["shot_node_id"], "VIDEO")
            await cdp.wait_for(
                "(() => [...document.querySelectorAll('.canvas-card')].some(card => card.textContent.includes('视频候选')))()",
                timeout=30,
            )
            candidate_text = await cdp.evaluate(
                "(() => [...document.querySelectorAll('.canvas-card')].find(card => card.textContent.includes('视频候选')).textContent)()"
            )
            for expected in ("SIMULATED", "960×540", "5s", "待确认"):
                if expected not in candidate_text:
                    raise AssertionError(f"candidate card missing {expected}: {candidate_text}")
            if (
                await cdp.evaluate("Boolean(document.querySelector('.canvas-card video'))")
                is not True
            ):
                raise AssertionError("candidate video preview missing")
            candidate_shot = await cdp.screenshot("1b-1440-candidate.png")

            await open_generation(cdp, data["shot_node_id"], "VIDEO")
            await cdp.wait_for(
                "document.querySelector('.context-video-panel').textContent.includes('模拟视频禁止采用')"
            )
            await cdp.wait_for("Boolean(document.querySelector('.video-job-card'))")
            desktop_video_metrics = await page_metrics(cdp)
            if not await click_text(
                cdp, "放弃候选", "document.querySelector('.context-video-panel')"
            ):
                raise AssertionError("reject candidate action missing")
            await cdp.wait_for(
                "document.querySelector('.context-video-panel').textContent.includes('已标记放弃')"
            )
            rejected_shot = await cdp.screenshot("1b-1440-candidate-rejected.png")

            await cdp.set_viewport(768, 1024)
            await open_generation(cdp, data["shot_node_id"], "VIDEO")
            await cdp.wait_for("Boolean(document.querySelector('.video-job-card'))")
            if not await click_text(
                cdp, "展开参数与模型目录", "document.querySelector('.context-video-panel')"
            ):
                raise AssertionError("video model catalog toggle missing at tablet width")
            await cdp.wait_for("Boolean(document.querySelector('.context-video-panel .model-catalog'))")
            tablet_metrics = await page_metrics(cdp)
            tablet_shot = await cdp.screenshot("1b-768x1024.png")
            await scroll_selector_into_view(cdp, ".context-video-panel .model-catalog")
            tablet_catalog_shot = await cdp.screenshot("1b-768x1024-video-model-catalog.png")
            await cdp.evaluate(
                "document.querySelector('[data-testid=canvas-inspector-host] .canvas-inspector__close').click()"
            )
            await click_text(cdp, "适应视口")
            launcher_after_close = await cdp.evaluate(
                "(() => { const el=document.querySelector('[data-testid=canvas-agent-launcher]'); return el ? getComputedStyle(el).display : null; })()"
            )
            if launcher_after_close == "none":
                raise AssertionError("AI launcher did not return after closing mobile inspector")
            await cdp.wait_for(
                "(() => [...document.querySelectorAll('.canvas-card')].some(card => card.textContent.includes('来源：镜头03 v1')))()"
            )
            tablet_relation_shot = await cdp.screenshot("1b-768x1024-candidate-source.png")

            await cdp.set_viewport(390, 844)
            await open_generation(cdp, data["shot_node_id"], "VIDEO")
            await cdp.wait_for("Boolean(document.querySelector('.video-job-card'))")
            if not await click_text(
                cdp, "展开参数与模型目录", "document.querySelector('.context-video-panel')"
            ):
                raise AssertionError("video model catalog toggle missing at mobile width")
            await cdp.wait_for("Boolean(document.querySelector('.context-video-panel .model-catalog'))")
            mobile_metrics = await page_metrics(cdp)
            if mobile_metrics["launcherDisplay"] != "none":
                raise AssertionError("AI launcher overlaps inspector on mobile")
            mobile_shot = await cdp.screenshot("1b-390x844.png")
            await scroll_selector_into_view(cdp, ".context-video-panel .model-catalog")
            mobile_catalog_shot = await cdp.screenshot("1b-390x844-video-model-catalog.png")
            await cdp.evaluate(
                "document.querySelector('[data-testid=canvas-inspector-host] .canvas-inspector__close').click()"
            )
            await click_text(cdp, "适应视口")
            launcher_after_mobile_close = await cdp.evaluate(
                "(() => { const el=document.querySelector('[data-testid=canvas-agent-launcher]'); return el ? getComputedStyle(el).display : null; })()"
            )
            if launcher_after_mobile_close == "none":
                raise AssertionError("AI launcher did not return after closing mobile inspector")
            await cdp.wait_for(
                "(() => [...document.querySelectorAll('.canvas-card')].some(card => card.textContent.includes('来源：镜头03 v1')))()"
            )
            mobile_relation_shot = await cdp.screenshot("1b-390x844-candidate-source.png")

            desktop_metrics = None
            await cdp.set_viewport(1440, 900)
            await cdp.call(
                "Page.navigate",
                {
                    "url": f"{APP_BASE}/projects/{data['project_id']}/workflows/{data['workflow_id']}"
                },
            )
            await cdp.wait_for("document.readyState === 'complete'")
            await cdp.wait_for("Boolean(document.querySelector('[data-testid=canvas-shell]'))", 45)
            await cdp.wait_for(
                "(() => [...document.querySelectorAll('.canvas-card')].some(card => card.textContent.includes('已放弃')))()",
                timeout=30,
            )
            desktop_metrics = await page_metrics(cdp)
            refresh_shot = await cdp.screenshot("1b-1440-refresh-rejected.png")

            evidence = {
                "status": "passed",
                "runtime": {
                    "browser": "Google Chrome",
                    "api": "FastAPI 8001",
                    "frontend": "Vite 5175",
                    "database": os.environ["PYTEST_BROWSER_DATABASE_NAME"],
                    "redis": "redis://127.0.0.1:6379/4",
                    "agent_runtime": "deterministic-canvas-media-browser-runtime",
                    "production_provider": "simulated_video",
                    "real_video_provider": "not-configured",
                },
                "seed": data,
                "ui_job": {
                    "job_id": cancel_job["id"],
                    "task_id": cancel_job["production_task_id"],
                    "confirmation": True,
                    "status_after_create": "QUEUED",
                    "cancelled_status": "CANCELLED",
                },
                "agent_flow": {
                    "approval_requested": True,
                    "approval_text_has_simulated_boundary": True,
                    "approved": True,
                    "job_id": active_job["id"],
                    "task_id": active_job["production_task_id"],
                    "job_final_status": "SIMULATED_SUCCEEDED",
                    "business_link_visible": True,
                    "close_open_session_history_preserved": True,
                },
                "candidate_flow": {
                    "canvas_candidate_visible": True,
                    "video_preview": True,
                    "model_metadata": True,
                    "dimensions_duration": True,
                    "simulated_boundary": True,
                    "rejected": True,
                    "source_job_output_relation_persisted": True,
                    "source_relation_visible": True,
                    "refresh_recovered": True,
                },
                "image_fail_closed": image_fail_closed_evidence,
                "metrics": {
                    "1440x900": desktop_video_metrics,
                    "image_1440x900": desktop_image_metrics,
                    "image_768x1024": image_tablet_metrics,
                    "image_390x844": image_mobile_metrics,
                    "final_1440x900": desktop_metrics,
                    "768x1024": tablet_metrics,
                    "390x844": mobile_metrics,
                },
                "screenshots": [
                    image_shot,
                    image_tablet_shot,
                    image_mobile_shot,
                    confirmation_shot,
                    queued_shot,
                    cancelled,
                    approval_shot,
                    completed_shot,
                    candidate_shot,
                    rejected_shot,
                    tablet_shot,
                    tablet_catalog_shot,
                    tablet_relation_shot,
                    mobile_shot,
                    mobile_catalog_shot,
                    mobile_relation_shot,
                    refresh_shot,
                ],
                "console_errors": cdp.console_errors,
                "ignored_console_events": cdp.ignored_console_events,
                "page_errors": cdp.errors
                + [
                    error
                    for metric in (desktop_metrics, tablet_metrics, mobile_metrics)
                    for error in metric["pageErrors"]
                ],
                "request_failures": cdp.request_failures,
                "verified_at": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
            }
            for key in (
                "1440x900",
                "image_1440x900",
                "image_768x1024",
                "image_390x844",
                "final_1440x900",
                "768x1024",
                "390x844",
            ):
                metrics = evidence["metrics"][key]
                if metrics["horizontalOverflow"]:
                    raise AssertionError(f"horizontal overflow at {key}")
                if metrics["internalOverflow"]:
                    raise AssertionError(
                        f"internal horizontal overflow at {key}: {metrics['internalOverflow']}"
                    )
                if key not in {"final_1440x900"} and metrics["inspector"] is None:
                    raise AssertionError(f"generation inspector missing at {key}")
            if cdp.errors or cdp.console_errors:
                raise AssertionError(
                    f"browser errors: page={cdp.errors}, console={cdp.console_errors}"
                )
            (EVIDENCE / "browser-verification.json").write_text(
                json.dumps(evidence, ensure_ascii=False, indent=2),
                encoding="utf-8",
            )
            return evidence
        finally:
            stop_process(production)


async def verify_restart(data: dict[str, Any], evidence: dict[str, Any], cdp_port: int) -> None:
    page = requests_new_page(cdp_port)
    async with websockets.connect(
        page["webSocketDebuggerUrl"], max_size=100 * 1024 * 1024
    ) as websocket:
        cdp = CDP(websocket)
        await cdp.call("Page.enable")
        await cdp.call("Runtime.enable")
        await cdp.call("Log.enable")
        await cdp.call("Network.enable")
        await cdp.set_viewport(1440, 900)
        await cdp.call(
            "Page.navigate",
            {"url": f"{APP_BASE}/projects/{data['project_id']}/workflows/{data['workflow_id']}"},
        )
        await cdp.wait_for("document.readyState === 'complete'")
        await cdp.wait_for("Boolean(document.querySelector('[data-testid=canvas-shell]'))", 45)
        await cdp.wait_for(
            "(() => [...document.querySelectorAll('.canvas-card')].some(card => card.textContent.includes('已放弃')))()",
            timeout=30,
        )
        candidate_text = await cdp.evaluate(
            "(() => [...document.querySelectorAll('.canvas-card')].find(card => card.textContent.includes('视频候选')).textContent)()"
        )
        if "SIMULATED" not in candidate_text:
            raise AssertionError("restart candidate did not retain SIMULATED state")
        await cdp.evaluate("document.querySelector('[data-testid=canvas-agent-launcher]').click()")
        await cdp.wait_for(
            "Boolean(document.querySelector('[data-testid=canvas-agent-floating-window]'))"
        )
        await cdp.wait_for(
            "document.querySelector('[data-testid=canvas-agent-floating-window]').textContent.includes('已创建视频任务')",
            timeout=20,
        )
        screenshot = await cdp.screenshot("1b-1440-service-restart.png")
        evidence["restart"] = {
            "passed": True,
            "candidate_and_rejected_state_restored": True,
            "agent_history_restored": True,
            "screenshot": screenshot,
        }
        evidence["screenshots"].append(screenshot)
        evidence["console_errors"] = cdp.console_errors
        evidence["ignored_console_events"] = cdp.ignored_console_events
        evidence["page_errors"] = cdp.errors
        evidence["request_failures"] = cdp.request_failures
        (EVIDENCE / "browser-verification.json").write_text(
            json.dumps(evidence, ensure_ascii=False, indent=2),
            encoding="utf-8",
        )
        (EVIDENCE / "screenshot-dimensions.json").write_text(
            json.dumps(
                {
                    "status": "passed",
                    "target_viewports": ["1440x900", "768x1024", "390x844"],
                    "count": len(evidence["screenshots"]),
                    "screenshots": [
                        {
                            "name": item["name"],
                            "width": item["width"],
                            "height": item["height"],
                            "bytes": item["bytes"],
                            "sha256": item["sha256"],
                        }
                        for item in evidence["screenshots"]
                    ],
                },
                ensure_ascii=False,
                indent=2,
            ),
            encoding="utf-8",
        )


async def verify_image_model_catalog_fixture(
    data: dict[str, Any],
    evidence: dict[str, Any],
    cdp_port: int,
) -> None:
    capability = httpx.get(
        f"{API_BASE}/projects/{data['project_id']}/media/context-image-generation/capability"
    )
    capability.raise_for_status()
    capability_data = capability.json()
    if capability_data.get("default_model_id") is None:
        raise AssertionError("image test fixture did not expose a server-selected default model")
    ready_models = [
        model
        for model in capability_data.get("models", [])
        if model.get("available")
        and model.get("enabled")
        and model.get("project_enabled")
        and model.get("provider_configured")
        and model.get("verification_status") == "VERIFIED"
    ]
    if not ready_models:
        raise AssertionError("image test fixture did not satisfy the full ready contract")

    page = requests_new_page(cdp_port)
    async with websockets.connect(
        page["webSocketDebuggerUrl"], max_size=100 * 1024 * 1024
    ) as websocket:
        cdp = CDP(websocket)
        await cdp.call("Page.enable")
        await cdp.call("Runtime.enable")
        await cdp.call("Log.enable")
        await cdp.call("Network.enable")
        await cdp.set_viewport(1440, 900)
        await cdp.call(
            "Page.navigate",
            {"url": f"{APP_BASE}/projects/{data['project_id']}/workflows/{data['workflow_id']}"},
        )
        await cdp.wait_for("document.readyState === 'complete'")
        await cdp.wait_for("Boolean(document.querySelector('[data-testid=canvas-shell]'))", 45)
        await open_generation(cdp, data["shot_node_id"], "IMAGE")
        await cdp.wait_for(
            "document.querySelector('.context-image-panel').textContent.includes('Seedream')"
        )
        await asyncio.sleep(1)
        panel_state = await cdp.evaluate(
            """
(() => ({
  successBadges: [...document.querySelectorAll('.context-image-panel .ui-badge--success')]
    .map((el) => el.textContent.trim()),
  warningBadges: [...document.querySelectorAll('.context-image-panel .ui-badge--warning')]
    .map((el) => el.textContent.trim()),
  text: document.querySelector('.context-image-panel').textContent,
}))()
"""
        )
        if not panel_state["successBadges"]:
            raise AssertionError("ready image fixture has no green available-model badge")
        if panel_state["warningBadges"]:
            raise AssertionError("ready image fixture unexpectedly uses warning status tone")
        if "图片模型不可用" in panel_state["text"] or "暂无可用模型" in panel_state["text"]:
            raise AssertionError("ready image fixture still renders fail-closed model copy")

        await set_input(cdp, ".context-image-panel textarea", "仅验证服务端模型目录，不提交生成")
        await cdp.wait_for(
            "(() => { const b=[...document.querySelectorAll('.context-image-panel button')].find(x=>x.textContent.includes('预览并确认')); return Boolean(b && !b.disabled); })()"
        )
        if not await click_text(
            cdp, "预览并确认", "document.querySelector('.context-image-panel')"
        ):
            raise AssertionError("ready image confirmation action missing")
        await cdp.wait_for(
            "Boolean(document.querySelector('[data-testid=context-image-confirmation]'))"
        )
        confirmation_text = await cdp.evaluate(
            "document.querySelector('[data-testid=context-image-confirmation]').textContent"
        )
        for expected in ("质量", "格式", "费用状态", "锁定风险"):
            if expected not in confirmation_text:
                raise AssertionError(f"ready image confirmation missing {expected}")
        ready_desktop = await cdp.screenshot("1b-1440-image-model-ready.png")
        ready_desktop_metrics = await page_metrics(cdp)

        await cdp.set_viewport(768, 1024)
        if not await click_text(
            cdp, "展开高级参数", "document.querySelector('.context-image-panel')"
        ):
            raise AssertionError("ready image model catalog toggle missing at tablet width")
        await cdp.wait_for("Boolean(document.querySelector('.context-image-panel .model-catalog'))")
        await scroll_selector_into_view(cdp, ".context-image-panel .model-catalog")
        ready_tablet = await cdp.screenshot("1b-768x1024-image-model-ready.png")
        ready_tablet_metrics = await page_metrics(cdp)

        await cdp.set_viewport(390, 844)
        await scroll_selector_into_view(cdp, ".context-image-panel .model-catalog")
        ready_mobile = await cdp.screenshot("1b-390x844-image-model-ready.png")
        ready_mobile_metrics = await page_metrics(cdp)

        jobs = httpx.get(
            f"{API_BASE}/projects/{data['project_id']}/media/context-image-generation/jobs",
            params={"target_type": "SHOT", "target_id": data["shot_id"]},
        )
        jobs.raise_for_status()
        if jobs.json()["items"]:
            raise AssertionError("image-ready directory fixture unexpectedly created a Job")

        evidence["metrics"].update(
            {
                "image_ready_1440x900": ready_desktop_metrics,
                "image_ready_768x1024": ready_tablet_metrics,
                "image_ready_390x844": ready_mobile_metrics,
            }
        )
        evidence["screenshots"].extend([ready_desktop, ready_tablet, ready_mobile])
        evidence["image_model_fixture"] = {
            "status": "passed",
            "provider_request_sent": False,
            "default_model_id": capability_data["default_model_id"],
            "ready_model_ids": [model["id"] for model in ready_models],
            "success_badges": panel_state["successBadges"],
            "warning_badges": panel_state["warningBadges"],
            "confirmation_contains_quality_and_format": True,
            "job_count_after_preview_only": 0,
        }
        evidence["console_errors"].extend(cdp.console_errors)
        evidence["ignored_console_events"].extend(cdp.ignored_console_events)
        evidence["page_errors"].extend(cdp.errors)
        evidence["request_failures"].extend(cdp.request_failures)
        for key in ("image_ready_1440x900", "image_ready_768x1024", "image_ready_390x844"):
            metrics = evidence["metrics"][key]
            if metrics["horizontalOverflow"] or metrics["internalOverflow"]:
                raise AssertionError(f"ready image model catalog overflow at {key}: {metrics}")
        if cdp.errors or cdp.console_errors:
            raise AssertionError(
                f"ready image browser errors: page={cdp.errors}, console={cdp.console_errors}"
            )


def requests_new_page(cdp_port: int) -> dict[str, Any]:
    import requests

    response = requests.put(
        f"http://127.0.0.1:{cdp_port}/json/new?{APP_BASE}",
        timeout=10,
    )
    response.raise_for_status()
    return response.json()


def existing_application_page(cdp_port: int) -> dict[str, Any]:
    import requests

    response = requests.get(f"http://127.0.0.1:{cdp_port}/json/list", timeout=10)
    response.raise_for_status()
    targets = [
        target
        for target in response.json()
        if target.get("type") == "page" and str(target.get("url", "")).startswith(APP_BASE)
    ]
    if not targets:
        raise RuntimeError("no existing browser page is attached to the application")
    return targets[-1]


async def run() -> None:
    env = process_env()
    api = start_process(
        [
            str(BACKEND / ".venv" / "Scripts" / "python.exe"),
            "-m",
            "uvicorn",
            "app.main:app",
            "--host",
            "127.0.0.1",
            "--port",
            "8001",
        ],
        cwd=BACKEND,
        env=env,
        log_path=EVIDENCE / "api-browser.log",
    )
    vite = start_process(
        [
            "pnpm",
            "--config.verifyDepsBeforeRun=false",
            "dev",
            "--host",
            "127.0.0.1",
            "--port",
            "5175",
            "--strictPort",
        ],
        cwd=FRONTEND,
        env={**env, "VITE_API_PROXY_TARGET": "http://127.0.0.1:8001"},
        log_path=EVIDENCE / "vite-browser.log",
    )
    chrome_profile = Path(tempfile.mkdtemp(prefix="canvas-1b-chrome-"))
    chrome = None
    agent_worker = None
    try:
        wait_http(f"{API_BASE}/health/ready", 45)
        wait_http(APP_BASE, 45)
        await prepare_simulated_video_test_fixture()
        with httpx.Client(timeout=30) as client:
            data = seed(client)
        agent_env = {
            **env,
            "PYTHONPATH": str(BACKEND),
            "CANVAS_MEDIA_WORKFLOW_ID": data["workflow_id"],
            "CANVAS_MEDIA_NODE_ID": data["shot_node_id"],
        }
        agent_worker = start_process(
            [
                str(BACKEND / ".venv" / "Scripts" / "python.exe"),
                str(EVIDENCE / "deterministic_media_agent_worker.py"),
            ],
            cwd=BACKEND,
            env=agent_env,
            log_path=EVIDENCE / "agent-worker-browser.log",
        )
        chrome = start_process(
            [
                str(CHROME),
                "--remote-debugging-port=9222",
                "--remote-allow-origins=*",
                f"--user-data-dir={chrome_profile}",
                "--window-size=1440,960",
                "--no-first-run",
                "--no-default-browser-check",
                APP_BASE,
            ],
            cwd=ROOT,
            env=env,
        )
        deadline = time.monotonic() + 30
        while True:
            try:
                response = httpx.get("http://127.0.0.1:9222/json/version", timeout=2)
                if response.status_code == 200:
                    break
            except Exception:
                pass
            if time.monotonic() >= deadline:
                raise RuntimeError("Chrome debugging endpoint unavailable")
            time.sleep(0.25)
        evidence = await run_browser(data, 9222)
        stop_process(agent_worker)
        agent_worker = None
        stop_process(api)
        ready_image_env = {
            **env,
            "MEDIA_PROVIDER": "ark",
            "ARK_API_KEY": "browser-test-fixture-never-sent",
            "ARK_IMAGE_MODEL": "doubao-seedream-5.0-flash",
            "ARK_API_BASE_URL": "https://127.0.0.1:9/never-called",
        }
        api = start_process(
            [
                str(BACKEND / ".venv" / "Scripts" / "python.exe"),
                "-m",
                "uvicorn",
                "app.main:app",
                "--host",
                "127.0.0.1",
                "--port",
                "8001",
            ],
            cwd=BACKEND,
            env=ready_image_env,
            log_path=EVIDENCE / "api-image-ready-fixture.log",
        )
        wait_http(f"{API_BASE}/health/ready", 45)
        await verify_image_model_catalog_fixture(data, evidence, 9222)
        stop_process(api)
        api = None
        api = start_process(
            [
                str(BACKEND / ".venv" / "Scripts" / "python.exe"),
                "-m",
                "uvicorn",
                "app.main:app",
                "--host",
                "127.0.0.1",
                "--port",
                "8001",
            ],
            cwd=BACKEND,
            env=env,
            log_path=EVIDENCE / "api-restart.log",
        )
        wait_http(f"{API_BASE}/health/ready", 45)
        wait_http(APP_BASE, 45)
        await verify_restart(data, evidence, 9222)
    finally:
        stop_process(chrome)
        stop_process(agent_worker)
        stop_process(vite)
        stop_process(api)
        shutil.rmtree(chrome_profile, ignore_errors=True)


if __name__ == "__main__":
    asyncio.run(run())
