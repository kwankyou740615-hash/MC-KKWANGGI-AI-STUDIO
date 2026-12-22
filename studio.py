"""Create two aligned vertical MP4s and Korean subtitles, entirely on this computer."""
import argparse
from datetime import datetime
from fractions import Fraction
import json
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import uuid

from captions import parse, as_ass, as_srt
import demo

ROOT = Path(__file__).resolve().parent
SAMPLE = ROOT / "example.txt"
STILLS = {".jpg", ".jpeg", ".png", ".webp"}
VIDEO = {".mp4", ".mov", ".mkv", ".webm", ".m4v"}
AUDIO = {".mp3", ".wav", ".aac", ".m4a", ".flac", ".ogg"}
FONT = {"win32": "Malgun Gothic", "darwin": "Apple SD Gothic Neo"}.get(sys.platform, "Noto Sans CJK KR")


def binary(name):
    filename = name + (".exe" if sys.platform == "win32" else "")
    local = ROOT / "tools" / filename
    if local.is_file():
        return str(local)
    found = shutil.which(filename)
    if not found:
        raise RuntimeError(f"{filename} 파일을 찾을 수 없습니다. README의 준비 과정을 확인하세요.")
    return str(Path(found).resolve())


def run(tool, *args, folder=None):
    result = subprocess.run([binary(tool), "-hide_banner", "-loglevel", "error", *args],
                            cwd=folder, capture_output=True, encoding="utf-8", errors="replace",
                            stdin=subprocess.DEVNULL)
    if result.returncode:
        raise RuntimeError(f"{tool} 실행 실패\n{result.stderr.strip()[-1400:]}")
    return result.stdout


def probe(path):
    return json.loads(run("ffprobe", "-protocol_whitelist", "file", "-show_streams",
                          "-show_format", "-of", "json", str(path)))


def media_path(path, extensions):
    path = Path(path).expanduser().resolve(strict=True)
    if not path.is_file() or path.suffix.lower() not in extensions:
        raise ValueError(f"지원하지 않는 파일입니다: {path.name}")
    return path


def sources(folder, seconds, visual, music):
    if music:
        music = media_path(music, AUDIO)
        if not any(s["codec_type"] == "audio" for s in probe(music)["streams"]):
            raise ValueError("음원에 오디오 트랙이 없습니다.")
    if not visual:
        # One revolution is four seconds. Rendering it once is much faster on laptops.
        (folder / "record.ass").write_text(demo.record(4, FONT), encoding="utf-8")
        run("ffmpeg", "-f", "lavfi", "-i", "color=c=0x17233A:s=1080x1920:r=30:d=4",
            "-vf", "ass=record.ass", "-c:v", "libx264", "-threads", "4", "-preset",
            "ultrafast", "-crf", "10", "record.mp4", folder=folder)
        visual = folder / "record.mp4"
    else:
        visual = media_path(visual, STILLS | VIDEO)

    streams = probe(visual)["streams"]
    if not any(s["codec_type"] == "video" and not s.get("disposition", {}).get("attached_pic")
               for s in streams):
        raise ValueError("영상 또는 사진 트랙을 찾지 못했습니다.")
    still = visual.suffix.lower() in STILLS
    options = (["-f", "image2", "-pattern_type", "none", "-loop", "1", "-framerate", "30"]
               if still else ["-stream_loop", "-1"])
    args = [*options, "-protocol_whitelist", "file", "-i", str(visual)]
    if not music and any(s["codec_type"] == "audio" for s in streams):
        return args, "0:a:0"
    if not music:
        music = folder / "beat.wav"
        demo.backing(music, seconds)
    args.extend(["-stream_loop", "-1", "-protocol_whitelist", "file", "-i", str(music)])
    return args, "1:a:0"


def verify(path, seconds):
    info = probe(path)
    video = next((s for s in info["streams"] if s["codec_type"] == "video"), {})
    audio = next((s for s in info["streams"] if s["codec_type"] == "audio"), {})
    if (video.get("codec_name") != "h264" or video.get("pix_fmt") != "yuv420p"
            or video.get("width") != 1080 or video.get("height") != 1920
            or video.get("nb_frames") != str(seconds * 30)
            or Fraction(video["avg_frame_rate"]) != 30
            or audio.get("codec_name") != "aac"
            or audio.get("sample_rate") != "48000" or audio.get("channels") != 2
            or abs(float(audio.get("duration", 0)) - seconds) > 0.1
            or abs(float(info["format"]["duration"]) - seconds) > 0.1):
        raise RuntimeError(f"{path.name}의 규격 또는 길이가 맞지 않습니다.")
    run("ffmpeg", "-xerror", "-i", str(path), "-map", "0:v:0", "-map", "0:a:0",
        "-f", "null", "-")


def render(script, *, seconds=58, visual=None, music=None, output=ROOT / "output", report=print):
    cues = parse(script, seconds)
    binary("ffmpeg")
    binary("ffprobe")
    output = Path(output).expanduser().resolve()
    output.mkdir(parents=True, exist_ok=True)
    name = datetime.now().strftime("%Y%m%d-%H%M%S-") + uuid.uuid4().hex[:6]
    with tempfile.TemporaryDirectory(dir=output, prefix=".studio-") as temp:
        folder = Path(temp)
        result = folder / "result"
        result.mkdir()
        (result / "captions.srt").write_text(as_srt(cues), encoding="utf-8", newline="\n")
        (folder / "titles.ass").write_text(as_ass(cues, FONT), encoding="utf-8")
        report("화면과 음원을 준비합니다.")
        inputs, audio = sources(folder, seconds, visual, music)
        report("쇼츠와 CapCut 편집용 영상을 인코딩합니다.")
        # Apply a common crop and clock before splitting. Only one branch has captions.
        filters = ("[0:V:0]setpts=PTS-STARTPTS,fps=30,"
                   "crop=w='min(iw,ih*9/16/sar)':h='min(ih,iw*16/9*sar)',"
                   "scale=1080:1920:out_range=tv,setsar=1,format=yuv420p,"
                   "setparams=range=limited,split[clean][base];"
                   "[base]ass=titles.ass[captioned]")
        args = ["-xerror", *inputs, "-filter_complex", filters]
        for stream, filename in [("[clean]", "CapCut.mp4"), ("[captioned]", "Shorts.mp4")]:
            args += ["-map", stream, "-map", audio, "-t", str(seconds), "-map_metadata", "-1",
                     "-map_chapters", "-1", "-c:v", "libx264", "-preset", "veryfast",
                     "-threads", "4", "-crf", "18", "-pix_fmt", "yuv420p", "-r", "30",
                     "-af", f"asetpts=PTS-STARTPTS,afade=t=out:st={seconds-.4}:d=0.4",
                     "-c:a", "aac", "-b:a", "192k", "-ac", "2", "-ar", "48000",
                     "-movflags", "+faststart", str(result / filename)]
        run("ffmpeg", *args, folder=folder)
        for filename in ("Shorts.mp4", "CapCut.mp4"):
            report(f"{filename} 전체 재생 검사 중입니다.")
            verify(result / filename, seconds)
        # Keep incomplete exports hidden and never overwrite an earlier edit.
        destination = output / name
        result.rename(destination)
    return destination


def main():
    parser = argparse.ArgumentParser(description="세로 쇼츠와 CapCut 편집용 MP4 및 SRT 만들기")
    parser.add_argument("--script", type=Path, default=SAMPLE, help="UTF-8 자막 원고")
    parser.add_argument("--seconds", type=int, default=58, help="길이(1~60초)")
    parser.add_argument("--visual", type=Path, help="원본 영상 또는 사진")
    parser.add_argument("--music", type=Path, help="원본 소리를 대체할 음원")
    parser.add_argument("--output", type=Path, default=ROOT / "output", help="저장할 상위 폴더")
    opts = parser.parse_args()
    try:
        path = render(opts.script.read_text(encoding="utf-8-sig"), seconds=opts.seconds,
                      visual=opts.visual, music=opts.music, output=opts.output)
    except (ValueError, OSError, RuntimeError) as exc:
        parser.exit(1, f"제작 실패: {exc}\n")
    print(f"완료: {path}")


if __name__ == "__main__":
    main()
