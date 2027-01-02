"""
Settings for the sleep documentary channel bot. Change things here, not in the code.
"""

# ---- Channel ----
CHANNEL_NAME = "Lights Out Observatory"  # shown on the title screen, in titles and descriptions
OBSERVATORY_BRANDING = True  # applies to TOPIC="space"; False restores the legacy layouts
BRAND_PROMO_ASSETS = True   # include a portrait sharing card and draft copy in each release
BRAND_PODCAST_ART = True    # embed the show artwork in the chaptered MP3
BRAND_LONG_END_SECONDS = 10  # only when the screen has NOT already entered the dim phase

# What the channel is about. One topic per channel (a clear identity grows faster):
#   "space"   - the universe: planets, moons, stars, nebulae, galaxies, black holes, missions (recommended)
#   "science" - the calm wonders of Earth and life: oceans, weather, geology, forests, animals, the body
#   "history" - everyday life, customs and hardships of past eras
TOPIC = "space"

PROFILES = {
    "space": {
        "tagline": "Calm space documentaries for sleep",
        "niche": "calm, slow space documentaries for falling asleep: planets, moons, stars, nebulae, galaxies, "
                 "black holes, comets and the missions that explored them, told gently and accurately",
        "theme_guide": "one object, place or idea in the universe explored from many sides (e.g. the moons of "
                       "Jupiter, the life of a star, the edge of the solar system, how galaxies form, the Voyager "
                       "journey, Mars across the ages). No doom, no 'terrifying' hype, no speculation sold as fact.",
        "example": '"The Moons of Jupiter": "Io", "Europa (moon)", "Ganymede (moon)", "Callisto (moon)", "Galileo (spacecraft)"',
        "image_hint": "real astronomy images from NASA, ESA, ESO, Hubble, James Webb and space missions",
        "image_suffix": "NASA",
        "image_boost": r"hubble|webb|jwst|eso\b|nasa|esa\b|nebula|galaxy|cassini|voyager|juno|telescope|planet|moon",
        "tint": (0.88, 0.94, 1.06), "brightness": 0.86,
        "accent": (150, 190, 235), "text": (232, 238, 248),
        "title_suffix": "Space Documentary for Sleep",
        "hashtags": "#space #sleep #astronomy #relaxing",
        "voice_line": ("Far beyond the orbit of Neptune, the Sun is only a bright star among many. Out here, "
                       "in the cold and the quiet, ancient fragments of ice drift slowly, as they have for billions "
                       "of years, untouched and unhurried, in the long night of space."),
    },
    "science": {
        "tagline": "Calm science for sleep",
        "niche": "calm, slow science documentaries for falling asleep: the oceans, weather, rivers, mountains, "
                 "forests, animals, plants and the human body, told gently and accurately",
        "theme_guide": "one natural place, system or living world explored from many sides (e.g. life in the deep "
                       "ocean, how clouds and rain work, ancient forests, how the body sleeps, coral reefs). "
                       "No disasters as the main subject, nothing graphic or alarming.",
        "example": '"Life in the Deep Ocean": "Deep sea", "Hydrothermal vent", "Bioluminescence", "Anglerfish", "Mariana Trench"',
        "image_hint": "nature and science photographs, scientific illustrations and old natural-history plates",
        "image_suffix": "nature photograph",
        "image_boost": r"plate|illustration|photograph|underwater|forest|mountain|cloud|aurora|coral|macro|landscape",
        "tint": (0.95, 0.97, 1.0), "brightness": 0.8,
        "accent": (160, 210, 190), "text": (236, 242, 236),
        "title_suffix": "Science Documentary for Sleep",
        "hashtags": "#science #sleep #nature #relaxing",
        "voice_line": ("Deep below the surface, where sunlight never reaches, the ocean is cold, dark and still. "
                       "Here, tiny creatures glow softly as they drift, and the slow currents carry them onward, "
                       "as they have for countless thousands of years."),
    },
    "history": {
        "tagline": "Calm history for sleep",
        "niche": "calm, gentle history for falling asleep: everyday life, customs, work, food, homes, strange "
                 "rules and hardships of past eras, told slowly and peacefully",
        "theme_guide": "daily life, homes, food, work, jobs, travel, medicine, hygiene, sleep, clothing, festivals, "
                       "schooling, strange laws and customs of one era or place (ancient, medieval, early modern, "
                       "Victorian, non-European cultures too). Avoid wars and battles as the main subject, graphic "
                       "violence, and anything from the last 50 years.",
        "example": '"Daily Life in a Medieval Village": "Serfdom", "Open-field system", "Medieval cuisine"',
        "image_hint": "period paintings, engravings, manuscripts or maps",
        "image_suffix": "painting",
        "image_boost": r"painting|engraving|woodcut|etching|lithograph|illustration|drawing|\bmap\b|manuscript|miniature",
        "tint": (1.0, 0.85, 0.66), "brightness": 0.72,
        "accent": (222, 178, 96), "text": (242, 230, 204),
        "title_suffix": "History for Sleep",
        "hashtags": "#history #sleep #relaxing",
        "voice_line": ("Long ago, in a small village at the edge of the forest, the day ended slowly. Smoke rose from "
                       "the cottage roofs, the animals settled in the byre, and by the light of the fire, the family "
                       "gathered close, as the night grew quiet and still."),
    },
}
P = PROFILES[TOPIC]
TAGLINE = P["tagline"]
NICHE = P["niche"]

# ---- Series ----
# Episodes come in series (see series.py): each episode is one stop, starting where the last one ended.
# SERIES = the series to work on. Change it to jump to another series (its progress is kept).
# None = stand-alone episodes on new themes instead.
SERIES = "The Long Way Out"
NEXT_SERIES_AUTOMATICALLY = True   # when a series ends, start the next one in SERIES_ORDER
SERIES_ORDER = ["The Long Way Out", "Closer to the Sun", "The Life of a Star"]

# ---- Honesty and trust ----
# Spoken at the end of the welcome, every episode.
RESEARCH_LINE = "Tonight's journey was researched from published sources, which you'll find in the description."
# Added to every description.
DISCLOSURE = ("How this is made: the narration is a synthetic voice, and AI helps draft and check each script. "
              "Every script goes through source checks, and uncertain or disputed points are described as such. "
              "The documentary pictures come from space agencies, observatories and other licensed sources; "
              "the opening graphics, logo and night sky are decorative artwork, not observations. "
              "A person reviews every episode before it goes up. "
              "Sources and picture credits are listed here, and corrections are welcome.")

# ---- Videos ----
VIDEO_DAYS = ["Monday", "Wednesday", "Friday"]   # nights (Eastern) a new video is started
TARGET_MINUTES = 120             # 90-180 recommended; the video comes out close to this
WORDS_PER_MINUTE = 118           # matches the slow voice speed below (used to size the script)
SEGMENTS_MIN = 8                 # each video is a compilation of segments on one theme
SEGMENTS_MAX = 12
SEGMENT_MIN_SOURCES = 5          # per segment; all Wikipedia articles together count as ONE
SEGMENT_MIN_INDEPENDENT = 4      # sources that are not Wikipedia
RECHECKS = 2                     # times the fact-checker re-checks its own fixes before a segment is dropped
MAX_THEME_ATTEMPTS = 4

# ---- AI writer ----
# "gemini": free, slow but the bot pauses and resumes nightly until done (recommended).
# "claude": Haiku writes, Sonnet checks (about $0.50-1 per 2-hour video), with Gemini as backup.
AI = "gemini"
USE_CLAUDE = True
CLAUDE_WRITE_MODEL = "claude-haiku-5-5"
CLAUDE_CHECK_MODEL = "claude-sonnet-5-5"
CLAUDE_MAX_TOKENS = 8000
GEMINI_MODELS = ["gemini-flash-latest", "gemini-flash-lite-latest"]

# ---- Run time (GitHub stops jobs at 6 hours; the bot stops itself first and saves) ----
RUN_BUDGET_MINUTES = 290
RENDER_NEEDS_MINUTES = 150       # don't start the final render with less time left than this

# ---- Voice ----
TTS_PROVIDER = "kokoro"          # "kokoro" (free, runs on GitHub) or "edge" (Microsoft)
KOKORO_VOICE = "bm_george"       # older British storyteller (sample K01); run "Voice samples" to hear others
KOKORO_SPEED = 0.88              # below 1.0 = slower, calmer
KOKORO_PITCH = -1.0              # semitones: -1 or -2 makes the voice a little deeper (0 = unchanged)
VOICE = "en-GB-SoniaNeural"      # Microsoft fallback voice
VOICE_RATE = "-12%"
VOICE_PITCH = "-2Hz"
BEAT_PAUSE = 1.1                 # seconds of quiet between paragraphs (sleep pace)
END_PAUSE = 2.0

# ---- Picture and sound ----
FPS = 24
SECONDS_PER_IMAGE = 40           # each painting stays on screen about this long (30-70)
DISSOLVE_SECONDS = 3.0           # soft fade through darkness between pictures
BRIGHTNESS = P["brightness"]     # picture colour and brightness come from the topic (see PROFILES above)
KEN_BURNS = False                # True = very slow zoom on each picture (looks nicer, renders much slower)
INTRO_SECONDS = 10               # gentle title over the first picture
OUTRO_FADE_SECONDS = 25          # last picture fades to black while sound fades out
VIDEO_CRF = 30                   # higher = smaller file (still pictures compress very well)
VIDEO_MAXRATE = "1200k"          # keeps 3-hour files under GitHub's 2 GB limit

VOICE_LOUDNESS = -21             # narration level (LUFS): gentle, consistent from video to video
MUSIC_LOUDNESS = -33             # perceived loudness (LUFS) of the music bed: quiet, under the voice
# Soft background layer under everything:
#   "space_hum" - real spacecraft recordings (Voyager plasma waves, University of Iowa), slowed and softened
#   "rain"      - soft generated rain-like noise
#   "none"      - nothing
AMBIENCE = "space_hum"
AMBIENCE_LOUDNESS = -40          # very quiet: felt more than heard
RAIN = AMBIENCE != "none"        # (kept for older code)
RAIN_LOUDNESS = AMBIENCE_LOUDNESS

# Small, soft label on each picture: what it shows and which telescope or mission took it.
PICTURE_CAPTIONS = True

# The screen slowly fades to a near-black starfield so it doesn't light up the room; the voice carries on.
DIM_SCREEN = True
DIM_AFTER_MINUTES = 25
DIM_FADE_MINUTES = 5             # how long the fade to the starfield takes

# A quiet pause at every chapter change: place mid-roll ads only at these moments (the list comes in Telegram).
AD_BREAK_PAUSE_SECONDS = 5

# Also make an MP3 with chapter markers for Spotify / Apple Podcasts.
PODCAST_MP3 = True
PODCAST_BITRATE = "96k"
# Music outside YouTube (the podcast MP3 and the TikTok / Reels / Shorts clips). Music from YouTube's Audio
# Library may only be cleared for YouTube, so by default your /music tracks go into the YouTube video only:
#   "none"          - podcast and clips get no music (the podcast keeps the quiet space hum)
#   "public_domain" - podcast and clips use public-domain / CC0 recordings from Wikimedia Commons (free anywhere)
#   "same"          - use your /music tracks there too (only if every track's licence allows it)
MUSIC_OUTSIDE_YOUTUBE = "none"
MUSIC_FALLBACK_COMMONS = True    # if /music is empty, use public-domain calm classical recordings
MUSIC_FALLBACK_QUERIES = ["Gymnopedie Satie", "Gnossienne Satie", "Clair de lune Debussy", "Chopin nocturne",
                          "Musopen nocturne", "Debussy reverie", "Satie piano", "Musopen lullaby"]
MUSIC_DUCKING = False

# ---- Clips for TikTok / Reels / Shorts ----
CLIPS = 3
CLIP_MIN_WORDS = 130             # about 70 seconds at the sleep pace (TikTok pays only on 60s+ videos)
CLIP_MAX_WORDS = 175
CAPTION_FONT = "Montserrat"
CAPTION_SIZE = 84
CAPTION_WORDS_PER_LINE = 4
CAPTION_COLOR = "&H00DEE6E4" if TOPIC == "space" and OBSERVATORY_BRANDING else "&H00E6F0F5"
CAPTION_HIGHLIGHT = "&H0080A3BD" if TOPIC == "space" and OBSERVATORY_BRANDING else "&H0080C8F0"
CAPTION_FROM_BOTTOM = 640
ZOOM_AMOUNT = 0.06
CLIP_OUTRO_LINE = f"The full episode is on {CHANNEL_NAME}. Sleep well."

# ---- Housekeeping ----
REJECT_RETRY_DAYS = 183
GITHUB_FREE_MINUTES = 2000       # only matters for private repos (this one should be public: unlimited)
MINUTES_WARN_AT = 0.75

# Kept for the shared modules (not used by sleep videos).
MIN_SOURCES = SEGMENT_MIN_SOURCES
MIN_INDEPENDENT_SOURCES = SEGMENT_MIN_INDEPENDENT
MAX_TOPIC_ATTEMPTS = 8
MAX_PARTS = 1
TARGET_WORDS_MIN = 110
TARGET_WORDS_MAX = 150
OUTRO_LINE = CLIP_OUTRO_LINE
NEXT_PART_LINE = ""
SHORTS_AI_FIRST = "gemini"
SHORTS_OUTRO_ARTWORK = True

# ---- More picture sources ----
# Besides Wikimedia Commons, when it has too few pictures for a segment: NASA's image library, The Met,
# Art Institute of Chicago, Cleveland Museum of Art, Openverse, Wellcome Collection and Library of Congress
# (no keys needed), plus Europeana and the Smithsonian with their free keys (EUROPEANA_API_KEY, SMITHSONIAN_API_KEY).
EXTRA_PICTURE_SOURCES = True
EXTRA_PICTURE_MINUTES = 15   # at most this long spent on those extra searches per video
# Segments still short of pictures get stand-ins: real pictures of the same kind of thing (any spiral galaxy),
# captioned "an example of a spiral galaxy".
STAND_IN_PICTURES = True
