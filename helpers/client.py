"""Client for Suprsonic's hosted video server (https://suprsonic.ai/v1/mcp/video).

The video is fetched there, so nothing here needs yt-dlp, FFmpeg, cookies or a proxy.
"""

import asyncio
import base64
import json
import os
import re
import time
from pathlib import Path
from urllib.parse import urlsplit

import httpx

VERSION = "1.0.1"
ENDPOINT = "https://suprsonic.ai/v1/mcp/video"
KEY_NAME = "SUPRSONIC_API_KEY"
KEY_PAGE = "https://suprsonic.ai/get-api-key?utm_source=agent-zero&utm_medium=plugin"
HEADERS = {
    "User-Agent": f"suprsonic-agent-zero/{VERSION}",
    "Accept": "application/json, text/event-stream",
}
CALL_TIMEOUT = 180
# A long video is fetched in the background: the same question is asked again, free, until it is there.
WAIT_LIMIT = 900


class VideoError(Exception):
    """A message the agent and its user can read as it is. `again`: it was the moment, not the video."""

    def __init__(self, message: str, again: bool = False):
        super().__init__(message)
        self.again = again


def check_key(key: str) -> str:
    key = (key or "").strip()
    if not key:
        raise VideoError(
            f"{KEY_NAME} is not set. The user adds it in Agent Zero under Settings > External Services > Secrets Management, "
            f"as a line {KEY_NAME}=omk_... A key comes with 25 free credits, without a card: {KEY_PAGE}"
        )
    if not re.fullmatch(r"[\x21-\x7e]+", key):
        raise VideoError(f"{KEY_NAME} holds a space or another character a key never has. Copy it again.")
    return key


def _answer(response: httpx.Response) -> dict:
    """The JSON-RPC answer, sent as JSON or as one server-sent event."""
    text = response.text
    if "text/event-stream" in response.headers.get("content-type", ""):
        lines = [line[5:] for line in text.splitlines() if line.startswith("data:")]
        text = lines[-1] if lines else ""
    try:
        body = json.loads(text)
    except ValueError:
        body = None
    if response.status_code == 401:
        raise VideoError(f"Suprsonic does not know this {KEY_NAME}. Copy it again from {KEY_PAGE}")
    if not isinstance(body, dict):
        raise VideoError(f"Suprsonic answered HTTP {response.status_code} without a result. Try again in a minute.")
    if isinstance(body.get("error"), dict):
        raise VideoError(str(body["error"].get("message") or "Suprsonic could not take this request."))
    if not isinstance(body.get("result"), dict):
        raise VideoError(str(body.get("error_description") or f"Suprsonic answered HTTP {response.status_code}."))
    return body["result"]


def read_result(result: dict) -> tuple[dict, list[bytes]]:
    """What a tool answered, and the picture sheets that came with it."""
    text = "".join(part.get("text", "") for part in result.get("content", []) if part.get("type") == "text")
    start = text.find("{")
    try:
        data, _ = json.JSONDecoder().raw_decode(text[start:]) if start >= 0 else ({}, 0)
    except ValueError:
        data = {}
    if result.get("isError"):
        said = str(data.get("message") or data.get("detail") or text.strip() or "The request failed.")
        raise VideoError(said, again=bool(data.get("is_retriable")))
    if not data:
        raise VideoError("Suprsonic answered without a result. Try again in a minute.")
    pictures = []
    for part in result.get("content", []):
        if part.get("type") == "image" and part.get("data"):
            pictures.append(base64.b64decode(part["data"]))
    return data, pictures


async def call(key: str, tool: str, arguments: dict, on_wait=None) -> tuple[dict, list[bytes]]:
    """Run one tool of the video server, and wait for a video that is still being fetched."""
    headers = {**HEADERS, "Authorization": f"Bearer {check_key(key)}"}
    body = {
        "jsonrpc": "2.0",
        "id": 1,
        "method": "tools/call",
        "params": {"name": tool, "arguments": {k: v for k, v in arguments.items() if v not in (None, "")}},
    }
    until = time.monotonic() + WAIT_LIMIT
    asked_again = False
    async with httpx.AsyncClient(headers=headers, timeout=CALL_TIMEOUT, follow_redirects=False) as client:
        while True:
            try:
                response = await client.post(ENDPOINT, json=body)
            except httpx.HTTPError as error:
                raise VideoError(f"Suprsonic could not be reached ({type(error).__name__}). Try again.") from None
            try:
                data, pictures = read_result(_answer(response))
            except VideoError as error:
                # A failed call is free, so what may work a moment later is asked once more before the agent hears of it.
                if not error.again or asked_again:
                    raise
                asked_again = True
                await asyncio.sleep(5)
                continue
            if data.get("status") != "processing":
                return data, pictures
            pause = min(max(float(data.get("retry_after_seconds") or 10), 3), 60)
            if time.monotonic() + pause > until:
                raise VideoError("The video is still being fetched. Ask for it again in a few minutes: that is free.")
            if data.get("job_id") and tool == "video-download":
                body["params"]["arguments"] = {"job_id": data["job_id"]}
            if on_wait:
                await on_wait()
            await asyncio.sleep(pause)


def file_name(name: str, fallback: str = "video") -> str:
    """A plain file name: no folders, no leading dot, nothing a shell trips over."""
    name = re.sub(r"[^\w.\- ]+", "_", Path(str(name or "")).name).strip(" ._")
    stem, dot, end = name.rpartition(".")
    return f"{stem[:120]}.{end[:8]}" if dot and stem else (name[:120] or fallback)


def free_path(folder: str, name: str) -> Path:
    """Where the file goes, never over one that is already there."""
    path = Path(folder) / file_name(name)
    count = 1
    while path.exists():
        count += 1
        path = path.with_name(f"{Path(file_name(name)).stem}-{count}{Path(file_name(name)).suffix}")
    return path


async def save(url: str, folder: str, name: str) -> Path:
    """Put the finished file in the agent's work folder. The key is not sent with this request."""
    if urlsplit(url).scheme != "https":
        raise VideoError("Suprsonic gave no download link for this video.")
    os.makedirs(folder, exist_ok=True)
    path = free_path(folder, name)
    part = path.with_name(path.name + ".part")
    try:
        async with httpx.AsyncClient(timeout=120, follow_redirects=True) as client:
            async with client.stream("GET", url) as response:
                response.raise_for_status()
                with open(part, "wb") as out:
                    async for piece in response.aiter_bytes(1 << 20):
                        out.write(piece)
        os.replace(part, path)
    except (httpx.HTTPError, OSError) as error:
        raise VideoError(f"The file could not be saved ({type(error).__name__}). Its link works for an hour: {url}") from None
    finally:
        part.unlink(missing_ok=True)
    return path
