"""Full-song timeline, transcription and local compositing."""
import json
import math
import tempfile
import textwrap
from pathlib import Path

from captions import Cue, as_srt, header, stamp
from studio import FONT, probe, run


def analyze(song, report):
    import librosa
    import numpy as np
    from faster_whisper import WhisperModel

    report("박자와 에너지 분석 중")
    with tempfile.TemporaryDirectory() as tmp:
        wav = Path(tmp) / "audio.wav"
        run("ffmpeg", "-protocol_whitelist", "file", "-i", str(song),
            "-vn", "-ac", "1", "-ar", "16000", str(wav))
        y, sr = librosa.load(wav, sr=None)
        length = len(y) / sr
        _, beats = librosa.beat.beat_track(y=y, sr=sr, units="time")
        cuts = [0.]
        average = np.mean(abs(y))
        while length - cuts[-1] > 7.8:
            start = cuts[-1]
            level = np.mean(abs(y[int(start*sr):int((start+5)*sr)]))
            target = 4 if level > average else 6
            options = [b for b in beats if 3 <= b-start <= 7.8 and length-b >= 1]
            cuts.append(float(min(options, key=lambda b: abs(b-start-target)))
                        if options else start+target)
        cuts.append(length)
        report("한국어 가사 인식 중 · 첫 실행 시 모델 다운로드")
        segments, _ = WhisperModel("small", device="cpu", compute_type="int8").transcribe(
            str(wav), language="ko", word_timestamps=True, condition_on_previous_text=False)
        rows = []
        for seg in segments:
            words = seg.words or []
            for i in range(0, len(words), 7):
                group = words[i:i+7]
                line = "".join(w.word for w in group).strip()
                if line and group[-1].end > group[0].start:
                    rows.append([group[0].start, group[-1].end, line])
        return cuts, rows


def subtitles(folder, rows, highlights, duration):
    ass = header(FONT).replace("X: 1080", "X: 1920").replace("Y: 1920", "Y: 1080")
    cues = []
    for i, (a, b, line) in enumerate(rows):
        if any(c in line for c in "{}\\<>\r\n"):
            raise ValueError("가사 특수문자를 확인하세요.")
        lines = tuple(textwrap.wrap(line, width=22))
        if not 1 <= len(lines) <= 3:
            raise ValueError(f"{i+1}번 가사를 1~3줄 분량으로 수정하세요.")
        start, end = round(a*100), round(b*100)
        if not 0 <= start < end <= math.ceil(duration*100):
            raise ValueError(f"{i+1}번 가사 시간을 확인하세요.")
        cues.append(Cue(start, end, lines))
        color = "00FFFF" if i+1 in highlights else "FFFFFF"
        style = rf"{{\an2\pos(960,970)\fs76\1c&H{color}&\fad(65,65)}}"
        ass += f"Dialogue: 1,{stamp(start)},{stamp(end)},Caption,,0,0,0,,{style}" + r"\N".join(lines) + "\n"
    (folder/"lyrics.ass").write_text(ass, encoding="utf8")
    (folder/"lyrics.srt").write_text(as_srt(cues), encoding="utf8")


def render(folder, song, cuts, clips, rows, plan, report):
    subtitles(folder, rows, plan["highlights"], cuts[-1])
    with tempfile.TemporaryDirectory(dir=folder) as tmp:
        work = Path(tmp)
        names = []
        for i, (a, b) in enumerate(zip(cuts, cuts[1:])):
            report(f"장면 편집 {i+1}/{len(cuts)-1}")
            clip = clips[i % len(clips)]
            if not any(s["codec_type"] == "video" and s.get("nb_frames") != "1"
                       for s in probe(clip)["streams"]):
                raise ValueError("움직이는 영상 파일을 선택하세요.")
            name = f"{i}.mp4"
            frames = round(b*30)-round(a*30)
            run("ffmpeg", "-protocol_whitelist", "file", "-stream_loop", "-1",
                "-i", str(clip), "-an", "-vf",
                "fps=30,scale=1920:1080:force_original_aspect_ratio=increase,crop=1920:1080,setsar=1",
                "-frames:v", str(frames), "-pix_fmt", "yuv420p", "-c:v", "libx264",
                "-preset", "veryfast", str(work/name))
            names.append(f"file '{name}'\n")
        (work/"list.txt").write_text("".join(names), encoding="ascii")
        run("ffmpeg", "-f", "concat", "-safe", "1", "-i", str(work/"list.txt"),
            "-protocol_whitelist", "file", "-i", str(song), "-map", "0:v:0", "-map", "1:a:0",
            "-vf", "ass=lyrics.ass", "-c:v", "libx264", "-preset", "veryfast",
            "-c:a", "aac", "-b:a", "256k", "-movflags", "+faststart", str(work/"MV.mp4"), folder=folder)
        tracks = probe(work/"MV.mp4")["streams"]
        for kind in ("video", "audio"):
            track = next(s for s in tracks if s["codec_type"] == kind)
            if abs(float(track["duration"])-cuts[-1]) > .15:
                raise ValueError("원곡과 출력 길이가 다릅니다.")
        (work/"MV.mp4").replace(folder/"MV.mp4")
    (folder/"youtube.json").write_text(json.dumps(plan, ensure_ascii=False, indent=2), encoding="utf8")
