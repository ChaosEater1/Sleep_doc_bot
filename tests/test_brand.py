"""Offline checks for branded production, using a drawn test picture.
Run from repository root: python -m unittest discover -s tests -v
No API requests, uploads or external audio downloads.
"""
import json
import shutil
import subprocess
import tempfile
import unittest
from contextlib import ExitStack
from pathlib import Path
from unittest.mock import patch

from PIL import Image, ImageDraw
from bot import brand, longrender, render
import config
import main_sleep

ROOT = Path(__file__).resolve().parents[1]
from tools import test_picture  # noqa: E402
PHOTO = test_picture.make(Path(tempfile.gettempdir()) / "lo_test_picture.jpg")
CREDIT = "Full Moon · Apollo 11 / NASA"
REC = {"caption": CREDIT, "artist": "NASA", "license": "Public domain (US)",
       "page": "https://commons.wikimedia.org/wiki/File:AS11-44-6667_-_Full_Moon_Photographed_From_Apollo_11_Spacecraft.jpg"}
SER = {"name": "The Long Way Out", "part": 1, "total": 29, "stop": {"name": "The Moon"},
       "about": "a slow journey outward from Earth", "prev": None, "next": "The Near-Earth Asteroids"}


class BrandTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.path = Path(self.tmp.name)

    def tearDown(self):
        self.tmp.cleanup()

    def verify_image(self, name, size):
        with Image.open(self.path / name) as im:
            self.assertEqual(im.size, size)
            self.assertEqual(im.mode, "RGBA" if name.endswith(".png") else "RGB")
            im.load()

    def test_assets(self):
        self.assertTrue(brand.enabled())
        for file, size in [("logo.png", (800, 800)), ("banner.jpg", (2560, 1440)),
                           ("podcast_cover.jpg", (3000, 3000))]:
            with Image.open(brand.ASSETS / file) as im:
                self.assertEqual(im.size, size)
                im.load()
        with Image.open(brand.ASSETS / "mark.png") as im:
            self.assertIn("A", im.mode)

    def test_layouts(self):
        t = self.path
        brand.thumbnail(PHOTO, "The Edge of the Observable Universe", 143, t/"thumb.jpg",
                        "Part 29", SER["name"], CREDIT)
        brand.title_frame(PHOTO, "Journey to the Edge of the Observable Universe", t/"open.jpg",
                         "Part 29", SER["name"], CREDIT)
        brand.long_end(t/"end.jpg")
        brand.short_frame(PHOTO, SER["name"], "Part 29", t/"clip.jpg", CREDIT)
        brand.short_fill(PHOTO, t/"fill.jpg")
        brand.short_overlay(SER["name"], "Part 29", t/"layer.png", CREDIT)
        brand.thumbnail_b(PHOTO, "The Edge of the Observable Universe", 143, t/"thumb_b.jpg", "Part 29", SER["name"], CREDIT)
        brand.short_cover(PHOTO, "The edge of our cosmic horizon", t/"cover.jpg", SER["name"], "Part 29", CREDIT)
        brand.short_end(t/"clipend.jpg")
        brand.promo(PHOTO, "The Edge of the Observable Universe", t/"promo.jpg", SER["name"], "Part 29", CREDIT)
        for name, dims in [("thumb.jpg", (1280,720)),("open.jpg",(1920,1080)),("end.jpg",(1920,1080)),
                           ("clip.jpg",(1080,1920)),("fill.jpg",(2160,3840)),("layer.png",(1080,1920)),("thumb_b.jpg",(1280,720)),("cover.jpg",(1080,1920)),("clipend.jpg",(1080,1920)),
                           ("promo.jpg",(1080,1350))]:
            self.verify_image(name, dims)
        self.assertLess((t/"thumb.jpg").stat().st_size, 2_000_000)
        with Image.open(t/"end.jpg") as im:
            self.assertLess(max(x[1] for x in im.getextrema()), 110)

    def test_long_unbroken_input(self):
        d = ImageDraw.Draw(Image.new("RGB", (800,400)))
        ft, lines, step = brand.fit(d, "Astronomical" * 40, 380, 250, 90, 20, True, 3)
        self.assertLessEqual(len(lines),3)
        self.assertTrue(all(d.textlength(l,font=ft)<=380 for l in lines))
        self.assertLessEqual(step*len(lines),250)

    def test_title_and_disclosure(self):
        title = main_sleep.full_title({"title":"A Calm Journey to the Edge of the Observable Universe"}, SER, 1)
        self.assertLessEqual(len(title), 100)
        self.assertIn("Part 1", title)
        description = main_sleep.description({"description":"Tonight we visit the Moon.", "tags":[]},
                                            [("0:00","Welcome")], [], "", SER, "")
        self.assertIn("Next stop", description)
        self.assertIn(config.DISCLOSURE, description)
        self.assertIn("automated", description)
        with patch.object(config,"OBSERVATORY_BRANDING",False):
            self.assertFalse(brand.enabled())
            self.assertIn(config.CHANNEL_NAME, main_sleep.full_title({"title":"The Moon"},SER,1))
        with patch.object(config,"TOPIC","history"):
            self.assertFalse(brand.enabled())

    @unittest.skipUnless(shutil.which("ffmpeg") and shutil.which("ffprobe"), "FFmpeg missing")
    def test_podcast_cover_chapters(self):
        audio = self.path/"silence.wav"
        subprocess.run(["ffmpeg","-y","-v","error","-f","lavfi","-i","anullsrc=r=44100:cl=stereo",
                        "-t","3",str(audio)],check=True)
        mp3 = self.path/"podcast.mp3"
        longrender.podcast_mp3(str(audio),[(0,"Welcome"),(1,"Moon")],"Test · Moon",str(mp3))
        probe = json.loads(subprocess.check_output(["ffprobe","-v","error","-show_streams","-show_chapters",
                                                   "-of","json",str(mp3)]))
        self.assertEqual(len(probe["chapters"]),2)
        self.assertTrue(any(s["codec_type"]=="audio" for s in probe["streams"]))
        self.assertTrue(any(s["codec_type"]=="video" and s["disposition"]["attached_pic"]==1
                            for s in probe["streams"]))

    def simulated_produce(self, dim):
        # Simulate only expensive I/O / TTS / codec steps, preserve genuine image grading,
        # branding, timelines, metadata, clip selection and file output paths.
        plan = {"theme":{"intro":"Welcome.","outro":"Goodnight.","theme":"The Moon",
                         "title":"The Moon: Our Quiet Companion","thumbnail_text":"The Moon"},
                "segments":[{"wiki":"Moon","result":{"title":"The Moon","beats":[{"text":"The Moon is a world in our sky. " * 20}]},
                             "sources":[{"name":"NASA","url":"https://science.nasa.gov/moon/"}]}]}
        timelines, clip_frames = [], []
        def narrate(beats, work):
            durs=[float(b.get("seconds",1.0)) for b in beats]
            return str(Path(work)/"silent.wav"),durs,[]
        def pictures(seg,n,work,tag,used_global,used_video,theme):
            orig=Path(work)/f"{tag}_original.jpg"
            shutil.copyfile(PHOTO,orig)
            img,_=longrender.grade(str(PHOTO),str(Path(work)/f"{tag}_0.jpg"),CREDIT)
            return [img], [REC]
        def vid(timeline,total,work,out,star=None):
            timelines.append((list(timeline),total,star))
            return out
        def short(imgs,durs,wds,narr,cw,path,**kw):
            clip_frames.append(imgs)
            return path
        with ExitStack() as stack:
            for obj,name,value in [(config,"DIM_SCREEN",dim),(config,"DIM_AFTER_MINUTES",0.08),
                (config,"DIM_FADE_MINUTES",0.02),(config,"INTRO_SECONDS",1),
                (config,"OUTRO_FADE_SECONDS",4),(config,"PODCAST_MP3",False),(config,"CLIPS",1)]:
                stack.enter_context(patch.object(obj,name,value))
            for obj,name,fn in [(main_sleep.voice,"narrate",narrate),(longrender,"segment_pictures",pictures),
                (longrender,"render_video",vid),(longrender,"mix_audio",lambda a,b,c,d:(d,"")),
                (longrender,"mux",lambda a,b,c:c),(render,"render",short)]:
                stack.enter_context(patch.object(obj,name,side_effect=fn))
            main_sleep.produce(plan,str(self.path),"Moon","Part 1",SER)
        frames,total,star=timelines[0]
        self.assertAlmostEqual(sum(t for _,t in frames), total)
        self.assertEqual(frames[0][1],1)
        self.assertTrue((self.path/"thumbnail.jpg").is_file())
        self.assertTrue((self.path/"promo.jpg").is_file())
        self.assertTrue((self.path/"clip1_cover.jpg").is_file())
        self.assertIn(REC["page"],(self.path/"clip1_copy.txt").read_text())
        self.assertIn("[add public episode URL]",(self.path/"promo_copy.txt").read_text())
        self.assertIn("fill_0",clip_frames[0][0])  # full-screen picture (zooms); logo etc. are a still layer
        self.assertTrue((self.path/"thumbnail_b.jpg").is_file())
        if dim:
            self.assertEqual(frames[-1][0],star)
        else:
            self.assertTrue(frames[-1][0].endswith("/end.jpg"))

    def test_integrated_produce_dim(self):
        self.simulated_produce(True)

    def test_integrated_produce_non_dim(self):
        self.simulated_produce(False)


if __name__ == "__main__":
    unittest.main()
