"""One timeline for the MP4 overlay and the editable UTF-8 SRT."""
from dataclasses import dataclass
from decimal import Decimal, InvalidOperation
import unicodedata


@dataclass(frozen=True)
class Cue:
    start: int  # centiseconds, matching ASS precision
    end: int
    lines: tuple[str, ...]


def split_text(text: str) -> tuple[str, ...]:
    # ASS treats braces, backslashes and HTML-like tags as markup in some players.
    if any(c in text for c in "{}\\<>") or any(ord(c) < 32 for c in text):
        raise ValueError("자막에 중괄호, 역슬래시, 꺾쇠 또는 제어 문자를 쓸 수 없습니다.")
    lines = tuple(s.strip() for s in text.split("/"))
    if len(lines) > 2 or not all(lines):
        raise ValueError("한 자막은 한두 줄로 쓰고 줄바꿈은 / 하나로 표시하세요.")
    if any(len(s) > 14 for s in lines):
        raise ValueError("한 줄에 공백 포함 14자까지 가능합니다. / 로 나눠 주세요.")
    return lines


def parse(script: str, seconds: int) -> list[Cue]:
    if not 1 <= seconds <= 60:
        raise ValueError("길이는 1~60초 사이의 정수로 입력하세요.")
    rows = [(n, s.strip()) for n, s in enumerate(script.lstrip("\ufeff").splitlines(), 1)
            if s.strip()]
    if not rows:
        raise ValueError("자막을 한 줄 이상 적어 주세요.")
    timed = "|" in rows[0][1]
    total = seconds * 100
    starts, captions = [], []
    for i, (n, row) in enumerate(rows):
        try:
            if ("|" in row) != timed or row.count("|") > 1:
                raise ValueError("모든 줄을 '시작 초 | 자막' 또는 자막만 쓰는 형식으로 통일하세요.")
            if timed:
                value, row = row.split("|")
                t = Decimal(value.strip())
                if not t.is_finite() or not 0 <= t < seconds or t.as_tuple().exponent < -2:
                    raise ValueError("시작 시간은 영상 길이 미만, 소수 둘째 자리까지 가능합니다.")
                start = int(t * 100)
            else:
                start = total * i // len(rows)
            if starts and start - starts[-1] < 50:
                raise ValueError("시작 시간은 이전 자막보다 0.5초 이상 늦어야 합니다.")
            starts.append(start)
            captions.append(split_text(unicodedata.normalize("NFC", row.strip())))
        except InvalidOperation:
            raise ValueError(f"{n}행의 시작 시간을 숫자로 입력하세요.") from None
        except ValueError as exc:
            raise ValueError(f"{n}행: {exc}") from None
    if total - starts[-1] < 50:
        raise ValueError("마지막 자막을 위한 시간이 0.5초 이상 필요합니다.")
    return [Cue(a, b, lines) for a, b, lines in zip(starts, starts[1:] + [total], captions)]


def stamp(cs: int, srt: bool = False) -> str:
    minutes, rest = divmod(cs, 6000)
    seconds, fraction = divmod(rest, 100)
    if srt:
        return f"00:{minutes:02}:{seconds:02},{fraction:02}0"
    return f"0:{minutes:02}:{seconds:02}.{fraction:02}"


def as_srt(cues: list[Cue]) -> str:
    return "".join(f"{i}\n{stamp(c.start, True)} --> {stamp(c.end, True)}\n"
                   + "\n".join(c.lines) + "\n\n" for i, c in enumerate(cues, 1))


def header(font: str) -> str:
    return f"""[Script Info]
ScriptType: v4.00+
PlayResX: 1080
PlayResY: 1920
WrapStyle: 2
ScaledBorderAndShadow: yes

[V4+ Styles]
Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, BackColour, Bold, Italic, Underline, StrikeOut, ScaleX, ScaleY, Spacing, Angle, BorderStyle, Outline, Shadow, Alignment, MarginL, MarginR, MarginV, Encoding
Style: Caption,{font},76,&H00FFFFFF,&H00FFFFFF,&H00170D0A,&H90201008,-1,0,0,0,100,100,0,0,1,5,2,5,0,0,0,1
Style: Art,{font},48,&H00FFFFFF,&H00FFFFFF,&H00000000,&H00000000,-1,0,0,0,100,100,0,0,1,0,0,7,0,0,0,1

[Events]
Format: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text
"""


def as_ass(cues: list[Cue], font: str) -> str:
    events = [header(font)]
    for cue in cues:
        size = min(86, 820 // max(map(len, cue.lines)))
        fade_in = 65 if cue.start else 0
        line = rf"{{\pos(500,1320)\fs{size}\fad({fade_in},65)}}" + cue.lines[0]
        if len(cue.lines) == 2:
            line += r"\N{\1c&H83E6FF&}" + cue.lines[1]
        events.append(f"Dialogue: 1,{stamp(cue.start)},{stamp(cue.end)},Caption,,0,0,0,,{line}\n")
    return "".join(events)
