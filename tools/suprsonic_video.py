"""Agent Zero tool: read, watch, subtitle, list or download a public video from its link."""

import os

from helpers import settings
from helpers.secrets import get_secrets_manager
from helpers.tool import Response, Tool
from usr.plugins.suprsonic_video.helpers.client import KEY_NAME, VideoError, call, free_path, save

# A longer text goes to a file the agent can search, so one long talk does not fill its memory.
SHOWN = 24000


def clock(seconds) -> str:
    seconds = int(float(seconds or 0))
    hours, minutes = seconds // 3600, seconds % 3600 // 60
    return f"{hours}:{minutes:02d}:{seconds % 60:02d}" if hours else f"{minutes}:{seconds % 60:02d}"


def number(value):
    try:
        return float(value) if value not in (None, "") else None
    except (TypeError, ValueError):
        raise VideoError(f"{value!r} is not a number of seconds.") from None


class SuprsonicVideo(Tool):
    async def execute(self, action="", url="", **kwargs) -> Response:
        actions = {
            "read": self.read,
            "watch": self.watch,
            "download": self.download,
            "subtitles": self.subtitles,
            "list": self.list,
        }
        action = str(action or self.method or "read").strip().lower()
        try:
            if action not in actions:
                raise VideoError(f"action is one of: {', '.join(actions)}.")
            if not str(url).startswith(("https://", "http://")):
                raise VideoError("url is the full link of the video, starting with https://.")
            await self.set_progress(f"Suprsonic: {action} {url}")
            text = await actions[action](str(url).strip(), kwargs)
        except VideoError as error:
            text = str(error)
        return Response(message=text, break_loop=False)

    async def ask(self, tool: str, arguments: dict):
        key = get_secrets_manager(self.agent.context).load_secrets().get(KEY_NAME) or os.environ.get(KEY_NAME, "")
        # A user who stops the agent or writes to it is heard while a long video is being fetched.
        return await call(key, tool, arguments, on_wait=self.agent.handle_intervention)

    def folder(self) -> str:
        return settings.get_settings()["workdir_path"]

    def show(self, head: str, text: str, name: str) -> str:
        if len(text) <= SHOWN:
            return f"{head}\n\n{text}"
        os.makedirs(self.folder(), exist_ok=True)
        path = free_path(self.folder(), name)
        path.write_text(text, encoding="utf-8")
        return (
            f"{head}\nThe whole text ({len(text):,} characters) is in {path}. Its beginning:\n\n{text[:SHOWN]}\n"
            f"[the rest is in {path}]"
        )

    async def read(self, url: str, args: dict) -> str:
        language = args.get("language")
        info, _ = await self.ask("video-info", {"url": url, "captions": language or "original", "caption_times": True})
        title, captions = info.get("title") or url, info.get("captions") or {}
        if captions.get("transcript"):
            lines = [f"[{clock(l.get('start'))}] {l.get('text', '')}" for l in captions.get("lines") or []]
            kind = "automatic captions" if captions.get("automatic") else "captions"
            head = f"{title} ({clock(info.get('duration_seconds'))}, {kind}, {captions.get('language')})"
            return self.show(head, "\n".join(lines) or captions["transcript"], f"{title}.txt")
        if info.get("captions_languages"):
            has = ", ".join(info["captions_languages"])
            return f"{title} has no captions in {language}. It has them in: {has}. Read it with one of those as language."
        # No captions at all: the sound is transcribed, in the language spoken.
        said, _ = await self.ask("transcribe", {"audio_url": url, "by_speaker": True})
        head = f"{title} ({clock(said.get('duration_seconds'))}, transcribed from the sound, {said.get('language')})"
        return self.show(head, said.get("transcript") or "Nobody speaks in this video.", f"{title}.txt")

    async def watch(self, url: str, args: dict) -> str:
        seen, sheets = await self.ask(
            "video-watch",
            {
                "url": url,
                "start_seconds": number(args.get("start_seconds")),
                "end_seconds": number(args.get("end_seconds")),
                "language": args.get("language"),
            },
        )
        title = seen.get("title") or url
        paths = []
        for sheet in sheets:
            os.makedirs(self.folder(), exist_ok=True)
            path = free_path(self.folder(), f"{title}-pictures.jpg")
            path.write_bytes(sheet)
            paths.append(str(path))
        head = f"{title}, {clock(seen.get('start_seconds'))} to {clock(seen.get('end_seconds'))}"
        text = f"On screen:\n{seen.get('shown') or 'No description.'}\n\nSaid:\n{seen.get('transcript') or 'Nothing.'}"
        if paths:
            text += "\n\nPictures, with the time in each corner (vision_load opens them): " + ", ".join(paths)
        if seen.get("next_start_seconds") is not None:
            text += f"\n\nThe video goes on: watch again with start_seconds {seen['next_start_seconds']}."
        return self.show(head, text, f"{title}-watched.txt")

    async def download(self, url: str, args: dict) -> str:
        audio = str(args.get("format") or "").lower() in ("mp3", "m4a")
        got, _ = await self.ask(
            "video-download",
            {
                "url": url,
                "format": str(args["format"]).lower() if args.get("format") else None,
                "quality": None if audio else str(args.get("quality") or "1080").lower().removesuffix("p"),
                "start_seconds": number(args.get("start_seconds")),
                "end_seconds": number(args.get("end_seconds")),
            },
        )
        path = await save(str(got.get("download_url") or ""), self.folder(), got.get("filename") or got.get("title") or "video.mp4")
        size = path.stat().st_size / 1e6
        quality = str(got.get("quality") or "")
        quality += "p" if quality.isdigit() else ""
        details = ", ".join(x for x in (clock(got.get("duration_seconds")), quality, f"{size:.1f} MB") if x)
        return f"Saved {got.get('title') or 'the video'} ({details}) to {path}"

    async def subtitles(self, url: str, args: dict) -> str:
        kind = "vtt" if str(args.get("format") or "").lower() == "vtt" else "srt"
        made, _ = await self.ask("subtitle", {"audio_url": url, "language": args.get("language"), "format": kind})
        os.makedirs(self.folder(), exist_ok=True)
        path = free_path(self.folder(), f"{made.get('title') or 'video'}.{kind}")
        path.write_text(made.get("subtitle_content") or "", encoding="utf-8")
        return f"Saved {made.get('utterance_count')} subtitles ({made.get('language')}) to {path}"

    async def list(self, url: str, args: dict) -> str:
        count = int(number(args.get("max_videos")) or 20)
        found, _ = await self.ask("video-info", {"url": url, "max_videos": min(max(count, 1), 200)})
        rows = [
            " | ".join(str(v) for v in (x.get("title"), clock(x.get("duration_seconds")), x.get("upload_date"), x.get("url")) if v)
            for x in found.get("videos") or []
        ]
        if not rows:
            return f"{found.get('title') or url} is one video, not a channel or playlist. Use action read or watch."
        return self.show(f"{found.get('title')}: {len(rows)} videos", "\n".join(rows), f"{found.get('title')}-videos.txt")
