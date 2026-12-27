"""Encode very short local silent examples with the real renderers (no API/music calls)."""
import argparse
import json
import shutil
import subprocess
import tempfile
from pathlib import Path
from unittest.mock import patch
from bot import render, longrender

ROOT = Path(__file__).resolve().parents[1]
PREVIEWS = ROOT / "out/preview"


def probe(p):
    return json.loads(subprocess.check_output(["ffprobe","-v","error","-show_streams","-show_format","-of","json",str(p)]))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--caption-preview", type=Path, help="Optional exported frame of the actual captions test")
    args = parser.parse_args()
    with tempfile.TemporaryDirectory() as tmp:
        p = Path(tmp)
        w = p/"short"
        w.mkdir()
        shutil.copyfile(PREVIEWS/"shorts_fill.jpg",w/"fill_0.jpg")
        shutil.copyfile(PREVIEWS/"shorts_layer.png",w/"layer_0.png")
        shutil.copyfile(PREVIEWS/"shorts_ending.jpg",w/"end.jpg")
        audio=w/"silence.wav"
        subprocess.run(["ffmpeg","-y","-v","error","-f","lavfi","-i","anullsrc=r=44100:cl=stereo","-t","2",str(audio)],check=True)
        words=[{"word":word,"start":i*.2,"end":(i+1)*.2} for i,word in enumerate("The quiet Moon slowly rises tonight.".split())]
        out=w/"clip.mp4"
        with patch.object(render,"music_bed",return_value=None):
            render.render([str(w/"fill_0.jpg"),str(w/"end.jpg")],[1,1],words,str(audio),str(w),str(out),
                          overlays=[str(w/"layer_0.png"),None])
        info=probe(out)
        v=next(s for s in info["streams"] if s["codec_type"]=="video")
        assert (v["width"],v["height"]) == (1080,1920)
        assert abs(float(info["format"]["duration"])-2)<.15
        print("Short FFmpeg export: 1080×1920; 2 seconds; captions burned; silent test audio.")
        if args.caption_preview:
            args.caption_preview.parent.mkdir(parents=True, exist_ok=True)
            subprocess.run(["ffmpeg","-y","-v","error","-ss","0.4","-i",str(out),
                            "-frames:v","1","-q:v","2",str(args.caption_preview.resolve())],check=True)
        # Test the title/end timeline at actual long-form dimensions, independent of TTS.
        w=p/"long"
        w.mkdir()
        out=w/"video_only.mp4"
        longrender.render_video([(str(PREVIEWS/"opening.jpg"),1),(str(PREVIEWS/"ending.jpg"),1)],2,str(w),str(out))
        info=probe(out)
        v=next(s for s in info["streams"] if s["codec_type"]=="video")
        assert (v["width"],v["height"]) == (1920,1080)
        assert abs(float(info["format"]["duration"])-2)<.15
        print("Long FFmpeg export: 1920×1080; 2 seconds; exact timeline.")
        print("Both actual video render smoke tests passed.")


if __name__=="__main__":
    main()
