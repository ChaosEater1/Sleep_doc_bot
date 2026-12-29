"""
The quiet background layer under the narration and music (config.AMBIENCE):

"space_hum": real spacecraft recordings, slowed to half speed (an octave lower), with the high, sharp parts
filtered away and a soft echo, so it becomes a low, gentle hum. A different stretch is taken for every video.
Only recordings whose licence was checked are listed below; each one needs the credit line that
credit() returns in every description (the bot adds it automatically).

"rain": soft generated rain-like noise.  "none": nothing.
"""
import random
import subprocess

import config

# Every file here was checked by hand: its own page states the licence quoted.
SOURCES = [
    {"url": "https://space.physics.uiowa.edu/voyager/V1PWS_Jupiter_1979-03-05T0000-2359.mp3",
     "what": "Voyager 1 plasma wave recordings from its Jupiter flyby (5 March 1979)",
     "page": "https://space.physics.uiowa.edu/voyager/v1pws_jupiter_flyby.html",
     "licence": "CC BY 3.0", "licence_url": "https://creativecommons.org/licenses/by/3.0/", "seconds": 4 * 3600},
    {"url": "http://www-pw.physics.uiowa.edu/voyager/V2PWS_Jupiter_1979-07-02T1556-1645.mp3",
     "what": "Voyager 2 plasma wave recordings from its arrival at Jupiter (2 July 1979)",
     "page": "https://space.physics.uiowa.edu/voyager/v2pws_jupiter_arrival.html",
     "licence": "CC BY 3.0", "licence_url": "https://creativecommons.org/licenses/by/3.0/", "seconds": 45 * 60},
]
TAKE = 900  # seconds taken from the recording; slowed to half speed this becomes 30 minutes, then loops


def credit(src):
    return (f"Space hum: slowed and softened from {src['what']}. Original space audio recordings provided "
            f"courtesy of NASA and The University of Iowa, https://space-audio.org/ ({src['page']}). "
            f"Licence: {src['licence']} ({src['licence_url']}).")


def space_hum(workdir):
    """Returns (path, source) or (None, None) if no recording could be fetched. Made once per video:
    a second call (the podcast's own mix) reuses the same hum."""
    import json
    import os
    cached = f"{workdir}/space_hum.json"
    if os.path.exists(cached) and os.path.exists(f"{workdir}/space_hum.wav"):
        with open(cached) as f:
            return f"{workdir}/space_hum.wav", json.load(f)
    order = SOURCES[:]
    random.shuffle(order)
    for src in order:
        start = random.randint(0, max(0, src["seconds"] - TAKE - 60))
        out = f"{workdir}/space_hum.wav"
        cmd = ["ffmpeg", "-y", "-loglevel", "error", "-rw_timeout", "30000000", "-ss", str(start), "-t", str(TAKE),
               "-i", src["url"],
               "-af", "aresample=44100,asetrate=22050,aresample=44100,highpass=f=35,lowpass=f=520,"
                      "aecho=0.8:0.6:140|290:0.35|0.22,lowpass=f=480,"
                      "afade=t=in:d=6,areverse,afade=t=in:d=6,areverse,"
                      f"loudnorm=I={config.AMBIENCE_LOUDNESS}:TP=-9:LRA=6,aformat=channel_layouts=stereo",
               "-ar", "44100", out]
        try:
            subprocess.run(cmd, check=True, timeout=600)
            dur = float(subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of",
                                        "default=nw=1:nk=1", out], capture_output=True, text=True).stdout or 0)
            if dur > 120:
                print(f"     space hum: {src['what']}, from {start // 60} min ({dur / 60:.0f} min after slowing)")
                with open(cached, "w") as f:
                    json.dump(src, f)
                return out, src
        except Exception as e:
            print(f"  ! space hum source failed ({src['url']}): {e}")
    return None, None
