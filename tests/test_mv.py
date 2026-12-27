import importlib.util
import tempfile
import unittest
from pathlib import Path
from unittest.mock import Mock, patch

from music_video import analyze, render
from studio import probe, run


@unittest.skipUnless(importlib.util.find_spec("faster_whisper"), "install requirements-mv.txt")
class MusicVideo(unittest.TestCase):
    def test_publish_gate(self):
        from providers import publish
        yt = Mock()
        channel = dict(id="UC1", snippet=dict(title="test"))
        with self.assertRaises(ValueError):
            publish(yt, channel, "UC2", None, {}, "public", lambda _: True)
        plan = dict(title="test", description="desc", hashtags=["#test"])
        self.assertIsNone(publish(yt, channel, "UC1", Path("."), plan, "public", lambda _: False))
        yt.videos.assert_not_called()

    def test_local(self):
        with tempfile.TemporaryDirectory() as d:
            folder = Path(d)
            song, clip = folder/"sound.wav", folder/"source.mp4"
            run("ffmpeg", "-f", "lavfi", "-i", "anullsrc=r=16000:cl=mono", "-t", "8.25", str(song))
            run("ffmpeg", "-f", "lavfi", "-i", "testsrc2=s=320x180:d=1", str(clip))
            with patch("faster_whisper.WhisperModel") as model:
                model.return_value.transcribe.return_value = ([], None)
                cuts, _ = analyze(song, print)
            self.assertEqual(len(cuts), 3)
            render(folder, song, cuts, [clip], [[1,3,"한글 자막"]], {"highlights":[1]}, print)
            info = probe(folder/"MV.mp4")["streams"]
            self.assertEqual((info[0]["width"], info[0]["height"]), (1920,1080))
            self.assertAlmostEqual(float(info[1]["duration"]), 8.25, delta=.05)
            self.assertIn("00FFFF", (folder/"lyrics.ass").read_text(encoding="utf8"))
            self.assertIn("한글 자막", (folder/"lyrics.srt").read_text(encoding="utf8"))

    def test_approved_upload(self):
        from providers import publish
        yt = Mock()
        channel = dict(id="UC1", snippet=dict(title="test"))
        plan = dict(title="test", description="desc", hashtags=["#test"])
        insert = yt.videos.return_value.insert
        insert.return_value.next_chunk.return_value = (None, {"id": "abc"})
        with patch("googleapiclient.http.MediaFileUpload"):
            url = publish(yt, channel, "UC1", Path("."), plan, "private", lambda _: True)
        self.assertEqual(url, "https://youtu.be/abc")
        self.assertEqual(insert.call_args.kwargs["body"]["status"]["privacyStatus"], "private")

    def test_google_refresh(self):
        from providers import connect
        with tempfile.TemporaryDirectory() as tmp:
            config = Path(tmp)/"oauth.json"
            config.write_text('{"installed":{"client_id":"demo","client_secret":"test"}}')
            with patch("providers.keyring") as vault, patch("google.oauth2.credentials.Credentials") as creds, patch("googleapiclient.discovery.build") as build:
                vault.get_password.return_value = "fake"
                creds.return_value.refresh_token = "new"
                build.return_value.channels.return_value.list.return_value.execute.return_value = {"items":[{"id":"abc"}]}
                _, channel = connect(config)
                self.assertEqual(channel["id"], "abc")
                creds.return_value.refresh.assert_called_once()
                vault.set_password.assert_called_once_with("MC-KKWANGGI-MV", "demo", "new")
