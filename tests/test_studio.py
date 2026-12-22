from pathlib import Path
import subprocess
import tempfile
import unittest

import captions
import studio


class TimelineTests(unittest.TestCase):
    def test_sample_timeline(self):
        cues = captions.parse(studio.SAMPLE.read_text(encoding="utf-8"), 58)
        self.assertEqual(len(cues), 15)
        self.assertEqual(cues[0].end, 200)
        self.assertEqual(cues[-1].end, 5800)
        self.assertTrue(all(a.end == b.start for a, b in zip(cues, cues[1:])))

    def test_plain_text(self):
        cues = captions.parse("\ufeff처음\n\n중간 / 두 줄\n끝\n", 10)
        self.assertEqual([(c.start, c.end) for c in cues], [(0, 333), (333, 666), (666, 1000)])
        self.assertEqual(cues[1].lines, ("중간", "두 줄"))

    def test_centiseconds_and_minute_rollover(self):
        cues = captions.parse("0.25 | 하나 / 둘\n2.75 | 마지막", 60)
        self.assertIn("00:00:00,250 --> 00:00:02,750\n하나\n둘", captions.as_srt(cues))
        self.assertIn("00:01:00,000", captions.as_srt(cues))
        self.assertIn("0:00:02.75,0:01:00.00", captions.as_ass(cues, studio.FONT))

    def test_invalid_script(self):
        for script in (" ", "1 | a\n1 | b", "a\n2 | b", "0 | a\nb", "-1 | a", "60 | x",
                       "0.001 | a", "nan | x", "xx | y", "x/y/z", "x/", " /b", "{hi}",
                       r"hello\N", "0|", "0|a\n0.49|b", "59.99|z", "한" * 15):
            with self.subTest(script=script), self.assertRaises(ValueError):
                captions.parse(script, 60)
        for seconds in (0, 61):
            with self.assertRaises(ValueError):
                captions.parse("a", seconds)

    def test_invalid_input_leaves_no_output(self):
        with tempfile.TemporaryDirectory() as folder:
            with self.assertRaises(ValueError):
                studio.render("0 | 자막\n0.1 | 오류", output=folder)
            self.assertFalse(list(Path(folder).iterdir()))


class RenderTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        try:
            cls.encoder = studio.binary("ffmpeg")
            studio.binary("ffprobe")
        except RuntimeError as exc:
            raise unittest.SkipTest(str(exc))

    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.folder = Path(folder.name) / "한글 작업 공간"
        self.folder.mkdir()

    def ffmpeg(self, *args):
        return subprocess.check_output([self.encoder, "-hide_banner", "-loglevel", "error", *args])

    def create(self, visual, music=None):
        return studio.render("0 | 첫 장면\n1 | 두 번째 / 자막", seconds=2, visual=visual,
                             music=music, output=self.folder, report=lambda msg: None)

    def test_still_alternate_audio_and_caption_pixels(self):
        image = self.folder / "밤 사진.png"
        music = self.folder / "반주.wav"
        self.ffmpeg("-f", "lavfi", "-i", "color=c=black:s=640x360", "-frames:v", "1", str(image))
        self.ffmpeg("-f", "lavfi", "-i", "sine=frequency=440:duration=0.7", str(music))
        out = self.create(image, music)
        self.assertEqual({f.name for f in out.iterdir()}, {"Shorts.mp4", "CapCut.mp4", "captions.srt"})
        self.assertIn("두 번째\n자막", (out / "captions.srt").read_text(encoding="utf-8"))

        def pixels(name):
            return self.ffmpeg("-ss", "1.3", "-i", str(out / name), "-frames:v", "1",
                               "-vf", "crop=1080:320:0:1160,format=gray", "-f", "rawvideo", "-")

        self.assertGreater(max(pixels("Shorts.mp4")), 180)
        self.assertLess(max(pixels("CapCut.mp4")), 20)

    def test_video_with_sound_loops_and_keeps_existing_files(self):
        video = self.folder / "원본.mp4"
        self.ffmpeg("-f", "lavfi", "-i", "testsrc2=s=320x180:r=24:d=0.75",
                    "-f", "lavfi", "-i", "sine=frequency=620:duration=0.75",
                    "-c:v", "libx264", "-c:a", "aac", str(video))
        original = video.read_bytes()
        out = self.create(video)
        self.assertEqual(video.read_bytes(), original)
        self.assertEqual(studio.probe(out / "Shorts.mp4")["streams"][0]["nb_frames"], "60")
        # Audio is identical in both outputs and the original tone is still audible after looping.
        def audio(name):
            return self.ffmpeg("-ss", "1.3", "-i", str(out / name), "-map", "0:a:0",
                               "-t", "0.1", "-f", "s16le", "-")
        track = audio("CapCut.mp4")
        self.assertEqual(track, audio("Shorts.mp4"))
        self.assertTrue(any(track))

    def test_full_range_jpeg(self):
        image = self.folder / "배경.jpg"
        self.ffmpeg("-f", "lavfi", "-i", "color=c=red:s=420x640", "-frames:v", "1",
                    "-pix_fmt", "yuvj420p", str(image))
        out = self.create(image)
        video = studio.probe(out / "Shorts.mp4")["streams"][0]
        self.assertEqual(video["pix_fmt"], "yuv420p")
        self.assertNotEqual(video.get("color_range"), "pc")

    def test_missing_source(self):
        with self.assertRaises(FileNotFoundError):
            self.create(self.folder / "missing.mp4")
        self.assertFalse(list(self.folder.iterdir()))


if __name__ == "__main__":
    unittest.main()
