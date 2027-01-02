# Sleep documentary channel bot

Makes calm, fact-checked **1.5–3 hour documentaries for sleep**, three times a week, on one topic of your choice:

| `TOPIC` in `config.py` | Videos like | Pictures |
|---|---|---|
| `"space"` (default, recommended) | "A Slow Journey Past Every Planet" | NASA, ESA and Hubble/Webb images, cool blue grade |
| `"science"` | "The Deep Ocean", "How the Body Heals" | nature and science photos, soft green-blue grade |
| `"history"` | "Daily Life in a Medieval Village" | period paintings and engravings, warm candle-light grade |

Pick one topic and keep it: a channel with one clear subject grows faster than a mixed one.

### What makes each episode different from the copycat channels
- **Series, not random topics.** Episodes come in series (`series.py`). The first, **The Long Way Out**, travels
  outward from Earth one stop per episode (the Moon, Mars, Jupiter… all the way to the edge of the observable
  universe), each episode picking up where the last one ended. Titles say "Part N"; descriptions say the last and
  next stop. When a series ends, the next one starts by itself.
- **Real, labelled pictures.** Real images from NASA, ESA, ESO, Hubble, Webb and other missions via Wikimedia
  Commons (anything marked as AI-made is never used). Each picture has a small, soft label: what it shows and
  which telescope or mission took it. Artists' illustrations are labelled as illustrations.
- **A signature sound.** A very quiet "space hum" made from real Voyager spacecraft recordings (University of
  Iowa, credited automatically in every description), under calm music.
- **Checkable sources.** The welcome says how the episode was researched; the description lists the sources and
  a ready-to-paste pinned "Sources & corrections" comment arrives in Telegram.
- **Names said correctly.** `pronunciations.txt` tells the voice how to say Betelgeuse, Io, Charon and more.
- **A screen that dims.** After 25 minutes the picture slowly fades to a near-black starfield, so the phone or
  TV doesn't light up the room. The voice carries on.
- **Gentle ad breaks.** A 5-second quiet pause at every chapter change, and a list of those times, so mid-roll
  ads never cut into a sentence.
- **A podcast version.** An MP3 of every episode, with chapter markers, for Spotify and Apple Podcasts.
- **Calm titles.** Curious, never clickbait, with the episode number and channel name. **Honest description:**
  every description says, warmly, how the episode is made.

Each video arrives in Telegram with:
- a **thumbnail** (with "PART N")
- the **title and description** (chapters, series info, sources, credits)
- the **pinned comment** text and the **ad-break times**
- a link to download the **video, subtitles and podcast MP3**
- **3 one-minute clips** for TikTok, Facebook Reels and YouTube Shorts

It runs free on GitHub (public repo = unlimited machine time) with free Gemini. If Gemini (or Wikipedia, or any
source website) doesn't answer, the video **pauses and carries on the next night**: nothing is lost and no topic
is rejected for it. A stop is only skipped if it genuinely doesn't have enough well-sourced material.

---

## One-time setup (about 30 minutes)

### 1. Create the YouTube channel
(Skip this and steps 2–5 if you already set the channel and repo up.)
1. On YouTube, click your profile picture → **Settings** → **Add or manage your channel(s)** → **Create a channel**.
   This makes a separate channel under the same Google login.
2. Name it **Lights Out Observatory** (it's already set in `config.py` → `CHANNEL_NAME`). YouTube shows straight
   away whether the **@handle** is free; if it isn't, try `@LightsOutObservatory`, `@LightsOutSky` or similar, or pick
   another name and change `CHANNEL_NAME` to match.
3. Leave `TOPIC = "space"` and `SERIES = "The Long Way Out"` in `config.py`.

### 2. Create the GitHub repo (PUBLIC)
1. On GitHub: **+** (top right) → **New repository**.
2. Name it, e.g. `sleep-doc-bot`, choose **Public**, and click **Create repository**.
   Public repos get unlimited free machine time. Your keys stay private in Secrets.
3. Click **uploading an existing file**.
4. Unzip the download, open the `sleep-bot` folder, select **everything inside it**, and drag it in.
5. Click **Commit changes**.
6. Check the **Actions** tab shows 3 workflows: *Make a sleep video*, *Voice samples* and *Weekly housekeeping*.
   If not, the hidden `.github` folder was left behind:
   - **Windows:** turn on View → Show → Hidden items, then upload `.github` on its own.
   - **Mac:** press Cmd+Shift+. in Finder, then upload `.github` on its own.

### 3. Add the secrets
In the new repo: **Settings → Secrets and variables → Actions → New repository secret**. Add:

| Name | Where to get it |
|---|---|
| `TELEGRAM_BOT_TOKEN` | The same Telegram bot as Historia Obscured (BotFather → `/mybots` → your bot → API Token). Or make a new bot so the two channels arrive in separate chats. |
| `TELEGRAM_CHAT_ID` | The same chat ID as the Historia Obscured bot |
| `GEMINI_API_KEY` | aistudio.google.com → **Get API key** → **Create API key in a new project**. A key in a new project gets its own free allowance, so the two channels don't compete. |
| `OPENALEX_API_KEY` | The same OpenAlex key as the Historia Obscured bot |
| `ANTHROPIC_API_KEY` | Optional: only if you set `AI = "claude"` in `config.py` |

Never paste keys into a chat. They only go in Secrets.

### 4. Check the permissions
**Settings → Actions → General → Workflow permissions**: choose **Read and write permissions** and click **Save**.
The bot needs this to save its progress and publish the videos as Releases.

### 5. Pick the voice
1. Go to **Actions → Voice samples → Run workflow**.
2. Ten soft voices arrive in Telegram, all reading the same calm paragraph.
3. Put the one you like in `config.py` → `KOKORO_VOICE` (and `KOKORO_SPEED`; lower is slower).

### 6. Make the first video
1. Go to **Actions → Make a sleep video → Run workflow** and type `yes` in "start".
2. Telegram tells you if it pauses and when it resumes.
3. Writing a 2-hour video takes many Gemini calls, so the first one may take a night or two.
4. After that, a new one starts every **Monday, Wednesday and Friday night** by itself.

---

## Posting a video (about 15 minutes)
1. **Download.** Telegram sends the thumbnail, title, description, pinned comment, ad-break times and a link. Open the
   link (the GitHub Release) and download `video.mp4`, `thumbnail.jpg`, `subtitles.srt` and `podcast.mp3`.
   Releases are deleted after 30 days, so download within a month.
2. **Upload** to the new channel:
   - Paste the title and description.
   - **Thumbnail:** Telegram sends two, A (branded layout) and B (full picture). Under Thumbnail choose
     **Test & Compare**, upload both, and YouTube shows each to viewers and keeps the one that gets watched more.
   - **Subtitles → Upload file** → `subtitles.srt`.
   - Audience: **No, it's not made for kids**.
   - Add it to the series playlist (make one playlist per series, e.g. "The Long Way Out", in order).
   - **Altered or synthetic content** question: answer it honestly. It's about realistic footage or voices that viewers could mistake for real people or events. A generic narration voice reading a documentary over paintings isn't that.
3. **Ad breaks** (once the channel is monetized): in YouTube Studio open the video → **Monetization** → **Ad breaks**,
   turn off automatic placement, and add a mid-roll at each time from the Telegram list (`ad_breaks.txt`). You don't
   have to use all of them; every other one is plenty.
4. **Pinned comment:** after it's published, post the "Sources & corrections" text from Telegram as a comment and
   **Pin** it (⋮ next to the comment → Pin). If a viewer reports a real mistake, edit the comment and add the
   correction under "Corrections".
5. **Schedule it for the evening:** around 8–9 PM Eastern, when people go to bed.
6. **Podcast (optional, free):** create a show once at creators.spotify.com (Spotify for Creators, which can also
   send it to Apple Podcasts), then upload each `podcast.mp3` as an episode with the same title and description.
7. **Post the 3 clips** from Telegram to TikTok, Facebook Reels and YouTube Shorts over the following days. Each one points viewers to the full video. Each clip comes with a cover picture; use it where the app lets you choose a cover.
   The **promo card** (also in Telegram) is for the Community tab, Instagram or Facebook once the episode is public.
8. **Skim before posting:** listen to a few minutes of the start, the middle and the end. Reviewing each video is part of what keeps the channel safely monetizable.

## Staying monetizable
YouTube won't pay for "inauthentic" mass-produced content. This bot is designed to support editorial originality, but automated checks do not guarantee eligibility:
- scripts are intended to have distinct, researched topics; human review is required
- each episode should offer a materially different question or narrative
- pictures are never reused between videos
- the space hum is taken from a different stretch of the recordings each time
- review and approve every video before it goes up

Don't upload the same video twice, or near-copies.

## Changing things: `config.py`
- **Topic** (`TOPIC`): set once, at the start
- **Series** (`SERIES`): which series to work on. Change it to jump to another series (progress on each series is
  kept); `None` makes stand-alone episodes. `NEXT_SERIES_AUTOMATICALLY` and `SERIES_ORDER` decide what comes next.
  Add or change series and stops in `series.py`.
- **Picture labels** (`PICTURE_CAPTIONS`), **dimming screen** (`DIM_SCREEN`, `DIM_AFTER_MINUTES`, `DIM_FADE_MINUTES`)
- **Background sound** (`AMBIENCE`: `"space_hum"`, `"rain"` or `"none"`; `AMBIENCE_LOUDNESS`)
- **Ad-break pauses** (`AD_BREAK_PAUSE_SECONDS`, 0 = none), **podcast MP3** (`PODCAST_MP3`)
- **The spoken research line and the description's "how this is made" text** (`RESEARCH_LINE`, `DISCLOSURE`)
- **Video length** (`TARGET_MINUTES`), **start nights** (`VIDEO_DAYS`)
- **Voice** (`KOKORO_VOICE`, `KOKORO_SPEED`, `BEAT_PAUSE`)
- **Look:** seconds per picture, fade length, colour grade and brightness (per topic, in `PROFILES`), optional slow zoom (`KEN_BURNS`, slower to render)
- **Sound:** music and background levels
- **AI:** `AI = "gemini"` (free, default) or `"claude"` (faster and more reliable, about $0.50–1 per video)

**Music:** put calm instrumental tracks in the `music` folder. YouTube Studio → Audio Library → filter "Attribution not required" → Ambient (space and science) or Classical (history), Calm. If the folder is empty, the bot uses public-domain classical recordings (Satie, Debussy, Chopin) from Wikimedia Commons.

**Pronunciations:** open `pronunciations.txt` on GitHub, click the pencil, add a line like
`Betelgeuse = beetle juice` (name as written = how to say it, in plain syllables), and commit. Subtitles keep the
real spelling.

**Space hum credit:** the recordings are free to use with credit (Creative Commons Attribution). The bot puts the
credit line in every description and in `credits.md`; keep it there. Only the recordings listed in
`bot/ambience.py` are used, each checked against its own licence page.

**Channel artwork:** `assets/brand/` holds the banner (`banner.jpg`), the profile picture (`logo_small.png`: the
dome is larger, so it reads well in YouTube's small circles; `logo.png` is the original), the emblem used in the
videos (`mark.png`) and the podcast cover (`podcast_cover.jpg`). Upload the banner and profile picture in YouTube
Studio → Customization → Branding.

## What runs when
| Workflow | When | What it does |
|---|---|---|
| Make a sleep video | Every night, 10:13 PM Eastern | Starts a new video on Mon/Wed/Fri, resumes a paused one on other nights |
| Weekly housekeeping | Sunday | Telegram summary; deletes Releases older than 30 days |
| Voice samples | By hand | Voice samples in Telegram |

## Files
- `main_sleep.py`: the nightly run
- `bot/sleep.py`: theme, research, writing and fact-checking
- `bot/longrender.py`: pictures, grading, fast long-video rendering, sound mix
- `bot/thumbnail.py`: the thumbnail template
- `series.py`: the series and their stops
- `pronunciations.txt`: how to say tricky names
- `bot/ambience.py`: the space hum (and its checked sources)
- `data/`: used themes, rejected themes, used pictures, saved progress, series progress, run log. The bot updates these itself; don't edit them by hand.


## Where the pictures come from

Each segment's pictures come from Wikimedia Commons first (NASA, ESA, ESO, Hubble and Webb pictures are there in bulk).
If Commons has too few for a segment, the bot also searches, in this order for space: the **NASA Image Library**,
the Smithsonian and Europeana (with their free keys), Openverse, then The Met, Art Institute of Chicago,
Cleveland Museum of Art, Wellcome Collection and the Library of Congress. It only takes pictures that are free to
reuse, and each result must match its search ("NGC 1300" never brings NGC 1365).

If a segment is still short, it gets **stand-ins**: real pictures of the same kind of thing (any spiral galaxy, any
radio telescope), captioned "… · an example of a spiral galaxy" so nobody takes them for the object itself.

Optional free keys (Settings → Secrets and variables → Actions, in THIS repo):
`EUROPEANA_API_KEY` (https://pro.europeana.eu/page/get-api) and `SMITHSONIAN_API_KEY` (https://api.data.gov/signup/).
Settings: `config.py`, "More picture sources".
