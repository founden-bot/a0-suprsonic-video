"""The client on its own, without the network: uv run --no-project --with httpx==0.28.1 --with pytest pytest -q tests"""

import asyncio
import json
import sys
from pathlib import Path

import httpx
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from helpers import client  # noqa: E402

REAL = httpx.AsyncClient
KEY = "omk_test"


def answer(data, error=False, pictures=()):
    text = ("Error:\n" if error else "") + json.dumps(data, indent=2) + "\n\n[12ms, 1 credits, 24 left]"
    content = [{"type": "text", "text": text}] + [{"type": "image", "data": p, "mimeType": "image/jpeg"} for p in pictures]
    return httpx.Response(200, json={"jsonrpc": "2.0", "id": 1, "result": {"content": content, "isError": error}})


@pytest.fixture
def server(monkeypatch):
    """Answers in turn, and keeps what was asked."""
    state = {"answers": [], "asked": []}

    def handle(request):
        state["asked"].append(request)
        return state["answers"].pop(0)

    monkeypatch.setattr(client.httpx, "AsyncClient", lambda **kw: REAL(transport=httpx.MockTransport(handle), **kw))

    async def now(_seconds):
        return None

    monkeypatch.setattr(client.asyncio, "sleep", now)
    return state


def run(coroutine):
    return asyncio.new_event_loop().run_until_complete(coroutine)


def body(request):
    return json.loads(request.content)["params"]


def test_reads_the_answer_and_its_pictures(server):
    server["answers"] = [answer({"title": "A", "shown": "x"}, pictures=["aGk="])]
    data, pictures = run(client.call(KEY, "video-watch", {"url": "https://a.b/v", "language": None}))
    assert data["title"] == "A" and pictures == [b"hi"]
    asked = server["asked"][0]
    assert asked.headers["authorization"] == "Bearer omk_test"
    assert asked.headers["user-agent"] == "suprsonic-agent-zero/1.0.1"
    assert body(asked) == {"name": "video-watch", "arguments": {"url": "https://a.b/v"}}


def test_waits_for_a_long_video_and_lets_the_agent_listen_meanwhile(server):
    server["answers"] = [
        answer({"status": "processing", "job_id": "j1", "retry_after_seconds": 5}),
        answer({"download_url": "https://f/x.mp4"}),
    ]
    heard = []

    async def listen():
        heard.append(1)

    data, _ = run(client.call(KEY, "video-download", {"url": "https://a.b/v"}, on_wait=listen))
    assert data["download_url"] and heard == [1]
    assert body(server["asked"][1])["arguments"] == {"job_id": "j1"}


def test_says_why_a_video_did_not_come(server):
    server["answers"] = [answer({"title": "failed", "message": "YouTube has no video at this link."}, error=True)]
    with pytest.raises(client.VideoError, match="YouTube has no video at this link."):
        run(client.call(KEY, "video-info", {"url": "https://a.b/v"}))


def test_asks_once_more_when_it_was_the_moment_and_not_the_video(server):
    slow = {"message": "Timeout after 45s", "is_retriable": True}
    server["answers"] = [answer(slow, error=True), answer({"title": "A"})]
    data, _ = run(client.call(KEY, "video-info", {"url": "https://a.b/v"}))
    assert data["title"] == "A" and len(server["asked"]) == 2
    server["answers"] = [answer(slow, error=True), answer(slow, error=True), answer({"title": "A"})]
    with pytest.raises(client.VideoError, match="Timeout"):
        run(client.call(KEY, "video-info", {"url": "https://a.b/v"}))
    assert len(server["answers"]) == 1


def test_a_missing_or_unknown_key_says_what_to_do(server):
    with pytest.raises(client.VideoError, match="Secrets Management"):
        run(client.call("", "video-info", {}))
    server["answers"] = [httpx.Response(401, json={"error": "invalid_token"})]
    with pytest.raises(client.VideoError, match="does not know this SUPRSONIC_API_KEY"):
        run(client.call(KEY, "video-info", {}))
    with pytest.raises(client.VideoError, match="never has"):
        client.check_key("omk_a\nb")


def test_an_answer_that_is_not_json_is_no_crash(server):
    server["answers"] = [httpx.Response(502, text="<html>")]
    with pytest.raises(client.VideoError, match="HTTP 502"):
        run(client.call(KEY, "video-info", {}))


def test_saves_the_file_without_the_key_and_never_over_another(server, tmp_path):
    server["answers"] = [httpx.Response(200, content=b"film"), httpx.Response(200, content=b"two")]
    first = run(client.save("https://f/x", str(tmp_path / "new"), "../../My film: part/one.mp4"))
    second = run(client.save("https://f/x", str(tmp_path / "new"), "one.mp4"))
    assert first == tmp_path / "new" / "one.mp4" and first.read_bytes() == b"film"
    assert second.name == "one-2.mp4" and second.read_bytes() == b"two"
    assert "authorization" not in server["asked"][0].headers
    assert not list((tmp_path / "new").glob("*.part"))


def test_a_failed_save_leaves_nothing_behind(server, tmp_path):
    server["answers"] = [httpx.Response(403)]
    with pytest.raises(client.VideoError, match="works for an hour"):
        run(client.save("https://f/x", str(tmp_path), "a.mp4"))
    assert list(tmp_path.iterdir()) == []
    with pytest.raises(client.VideoError, match="no download link"):
        run(client.save("file:///etc/passwd", str(tmp_path), "a.mp4"))


@pytest.mark.parametrize(
    "name, expected",
    [("a/b.mp4", "b.mp4"), ("..", "video"), ("", "video"), ("Ünï $(x).mp4", "Ünï _x_.mp4"), (".hidden", "hidden")],
)
def test_file_names_are_plain(name, expected):
    assert client.file_name(name) == expected
