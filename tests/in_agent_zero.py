"""Inside Agent Zero's own image: its loader finds the tool, its prompt lists it, and each action does its work.

docker run --rm --entrypoint /opt/venv-a0/bin/python -v "$PWD":/a0/usr/plugins/suprsonic_video -e SUPRSONIC_API_KEY \
  -w /a0 agent0ai/agent-zero:latest usr/plugins/suprsonic_video/tests/in_agent_zero.py
"""

import asyncio
import os
import subprocess
import sys

sys.path.insert(0, "/a0")
sys.argv = sys.argv[:1]

VIDEO = "https://www.youtube.com/watch?v=aircAruvnKk"
SHORT = "https://www.youtube.com/watch?v=jNQXAC9IVRw"
failed = []


def check(name, good, detail=""):
    print(("PASS " if good else "FAIL ") + name, "|", str(detail).replace("\n", " ")[:260], flush=True)
    if not good:
        failed.append(name)


def on_this_machine():
    """What Agent Zero does by itself: install yt-dlp and ask YouTube from here. Told, not judged."""
    subprocess.run([sys.executable, "-m", "pip", "install", "-q", "--target", "/tmp/dl", "yt-dlp"], check=False)
    done = subprocess.run(
        [sys.executable, "-m", "yt_dlp", "--simulate", "--print", "title", VIDEO],
        env={**os.environ, "PYTHONPATH": "/tmp/dl"}, capture_output=True, text=True,
    )
    print("TOLD yt-dlp from this machine |", (done.stdout.strip() or done.stderr.strip().splitlines()[-1])[:220], flush=True)


async def main():
    from agent import Agent
    from initialize import initialize_agent

    agent = Agent(0, initialize_agent())
    from extensions.python.system_prompt import _11_tools_prompt as tools_prompt

    build = getattr(tools_prompt, "build_prompt", None) or tools_prompt.get_tools_prompt
    prompt = build(agent)
    prompt = await prompt if asyncio.iscoroutine(prompt) else prompt
    check("the agent is told about the tool", "### suprsonic_video" in prompt)

    async def use(**args):
        tool = agent.get_tool("suprsonic_video", None, args, "", None)
        assert type(tool).__name__ == "SuprsonicVideo", f"loaded {type(tool).__name__}"
        await tool.before_execution(**args)
        response = await tool.execute(**args)
        await tool.after_execution(response)
        return response.message

    said = await use(action="read", url=VIDEO)
    check("read", "[0:" in said and "neural network" in said.lower() and len(said) > 9000, said)
    seen = await use(action="watch", url=SHORT)
    check("watch", "On screen:" in seen and "elephant" in seen.lower() and "-pictures" in seen, seen)
    got = await use(action="download", url=SHORT, quality="360")
    path = got.rsplit(" to ", 1)[-1]
    check("download", os.path.isfile(path) and open(path, "rb").read(12)[4:8] == b"ftyp", got)
    part = await use(action="download", url=SHORT, format="mp3")
    check("download the sound", os.path.isfile(part.rsplit(" to ", 1)[-1]) and part.endswith(".mp3"), part)
    subs = await use(action="subtitles", url=SHORT)
    check("subtitles", "-->" in open(subs.rsplit(" to ", 1)[-1]).read(), subs)
    many = await use(action="list", url="https://www.youtube.com/@3blue1brown", max_videos=3)
    check("list", many.count("https://www.youtube.com/watch") == 3, many)
    gone = await use(action="read", url="https://www.youtube.com/watch?v=XCvNW22QzKU")
    check("a deleted video is said to be deleted", "no video at this link" in gone, gone)
    other = await use(action="read", url=SHORT, language="fi")
    check("a language it lacks is said, with those it has", "It has them in: en" in other, other)
    check("a wrong action is explained", "action is one of" in await use(action="fly", url=VIDEO))
    key = os.environ.pop("SUPRSONIC_API_KEY")
    check("without a key it says where to put one", "Secrets Management" in await use(action="read", url=VIDEO))
    check("the key is in no answer", key not in "".join([said, seen, got, part, subs, many, gone]))


on_this_machine()
asyncio.run(main())
print("failed:", failed or "nothing", flush=True)
os._exit(1 if failed else 0)
