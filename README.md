# Suprsonic Video for Agent Zero

Give [Agent Zero](https://github.com/agent0ai/agent-zero) a video's link and it can read what is said, watch what is on
screen, make subtitles or save the file: YouTube, TikTok, Instagram, X, Facebook and most other public video pages.

The video is fetched by [Suprsonic](https://suprsonic.ai/?utm_source=agent-zero&utm_medium=readme), not by the machine
Agent Zero runs on. So it also works on a VPS or a cloud server, where YouTube answers yt-dlp and transcript libraries
with "Sign in to confirm you're not a bot".

## Set up

1. Install **Suprsonic Video** from the Plugin Hub, or clone it:
   ```bash
   git clone https://github.com/founden-bot/a0-suprsonic-video /a0/usr/plugins/suprsonic_video
   ```
2. [Get a key](https://suprsonic.ai/get-api-key?utm_source=agent-zero&utm_medium=readme): 25 free credits, without a card.
3. In Agent Zero, open **Settings > External Services > Secrets Management** and add this line:
   ```bash
   SUPRSONIC_API_KEY=omk_...
   ```

Start a new chat and ask, for example:

- "Summarize https://www.youtube.com/watch?v=aircAruvnKk with times."
- "What is on screen between minute 2 and 5 of this video?"
- "Save the sound of this TikTok as an MP3."
- "List the last 20 videos of this channel and read the three about pricing."

## What it does

One tool, `suprsonic_video`, with five actions:

| Action | What comes back | Credits |
| --- | --- | --- |
| `read` | Everything said, with times. Captions when the video has them, else transcribed from the sound | 1, without captions 3 for up to 10 minutes, then 1 per 2 minutes |
| `watch` | What is on screen and what is said, with times, up to 10 minutes a call, and the pictures as files | 5 |
| `download` | The video, a part of it or its sound, saved in Agent Zero's work folder | 3, sound alone 2 |
| `subtitles` | An SRT or VTT file | 2 for up to 10 minutes, then 1 per 2 minutes |
| `list` | The videos of a channel, playlist or account | 1 |

A failed call is free. After the free credits, 500 credits are $9 once, valid for 12 months, or take a monthly plan
([prices](https://suprsonic.ai/plans?utm_source=agent-zero&utm_medium=readme)).

A text longer than 24,000 characters is saved as a file with its beginning shown, so a long talk does not fill the
agent's memory.

## Tested inside Agent Zero

`tests/in_agent_zero.py` runs in Agent Zero's own Docker image: its loader finds the tool, its prompt lists it, and every
action is done once on a real YouTube video from a cloud machine. The
[runs are public](https://github.com/founden-bot/yt-dlp-suprsonic/actions/workflows/agent-zero.yml).

## What you should know

- It sends the video links and options the agent picks to `https://suprsonic.ai/v1/mcp/video`, with your key and
  `User-Agent: suprsonic-agent-zero/1.0.1`. Speech is transcribed by Suprsonic's speech providers.
  [Privacy](https://suprsonic.ai/privacy).
- It writes only the files you ask for, in the work folder, and never over one that is there. It runs no commands,
  installs nothing and has no updater. Agent Zero already holds the one library it needs (httpx).
- Your key stays in Agent Zero's secrets. It is never shown to the model or put in an answer.
- It is for public videos you have the right to use. Private and signed-in videos do not work.

**Turn it off** with its switch in the plugin list, or delete `/a0/usr/plugins/suprsonic_video`.

## License

MIT. Made by [Suprsonic](https://suprsonic.ai/?utm_source=agent-zero&utm_medium=readme). Questions: support@suprsonic.ai, or
an issue here.

## Video Download, Clipping (50 Clips / 3 Credits), S3/R2 & Credit Packs

- **Video download & S3/R2 delivery (`POST /v1/video/download`):** Pull MP4, MP3, or M4A from YouTube, TikTok, Instagram Reels, Facebook, and X without cloud IP bot walls. Pass `upload_url` for direct S3/R2/GCS PUT (`npm install youtube-to-s3 youtube-to-r2`).
- **Frame-accurate clipping (`start_seconds` / `end_seconds`):** Cut up to **50 clips from one video within 24 hours for 3 credits total**.
- **Hosted Video MCP (Claude, Codex, Cursor, ChatGPT):** `https://suprsonic.ai/v1/mcp/video` ([Setup](https://suprsonic.ai/mcp?utm_source=github&utm_medium=readme&utm_campaign=agentzero-gh)).
- **Prepaid packs (valid 12 months, no subscription) & Pro plan (failed calls cost 0 credits):**
  - [Starter Pack ($9 once, 500 credits)](https://suprsonic.ai/get-api-key?buy_pack=starter_500&utm_source=github&utm_medium=readme&utm_campaign=agentzero-gh)
  - [Builder Pack ($25 once, 2,000 credits)](https://suprsonic.ai/get-api-key?buy_pack=builder_2000&utm_source=github&utm_medium=readme&utm_campaign=agentzero-gh)
  - [Pro Plan ($29/mo, 2,000 credits/mo, 7-day free trial)](https://suprsonic.ai/plans?plan=pro&utm_source=github&utm_medium=readme&utm_campaign=agentzero-gh)
