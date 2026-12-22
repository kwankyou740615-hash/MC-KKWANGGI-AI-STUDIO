"""Original record animation and 120 BPM backing loop. No network or sample files."""
from array import array
from math import cos, exp, pi, sin, tau, tanh
from pathlib import Path
import random
import sys
import wave

from captions import header, stamp


def record(seconds: int, font: str) -> str:
    events = [header(font)]
    end = seconds * 100

    def add(body, start=0, stop=end):
        events.append(f"Dialogue: 0,{stamp(start)},{stamp(min(stop, end))},Art,,0,0,0,,{body}\n")

    def ink(hex_rgb):
        return r"\1c&H" + hex_rgb[4:] + hex_rgb[2:4] + hex_rgb[:2] + "&"

    def label(x, y, text, size, color, spacing=0):
        add(r"{\an5\pos(%d,%d)\fs%d\fsp%d%s}%s" % (x, y, size, spacing, ink(color), text))

    def shape(path, color, extra=""):
        add(r"{\pos(0,0)\p1%s%s}%s" % (ink(color), extra, path))

    def circle(x, y, r, color, extra=""):
        k = round(r * 0.552285)
        shape(f"m {x-r} {y} b {x-r} {y-k} {x-k} {y-r} {x} {y-r} "
              f"{x+k} {y-r} {x+r} {y-k} {x+r} {y} "
              f"{x+r} {y+k} {x+k} {y+r} {x} {y+r} "
              f"{x-k} {y+r} {x-r} {y+k} {x-r} {y}", color, extra)

    ivory, coral, gold = "FFF3D9", "FF7155", "FFE583"
    label(540, 210, "M I D N I G H T", 40, gold, 4)
    label(540, 302, "STEREO", 115, ivory, 6)
    circle(540, 778, 377, "090E1A")
    circle(540, 755, 374, coral)
    circle(540, 755, 367, "0F1524")
    for radius in range(349, 125, -13):
        circle(540, 755, radius, "293049")
        circle(540, 755, radius - 2, "101627")
    rotation = r"\org(540,755)\t(0,%d,\frz%d)" % (seconds * 1000, -90 * seconds)
    for angle in (0, pi):
        # Short reflected arcs along the grooves.
        for r in range(349, 145, -13):
            points = [(round(540 + cos(angle+t/100)*r), round(755 + sin(angle+t/100)*r))
                      for t in range(-30, 31, 5)]
            path = "m %d %d l " % points[0] + " ".join("%d %d" % p for p in points[1:])
            shape(path + " " + " ".join(f"{x} {y+3}" for x, y in reversed(points)),
                  "4B5979", rotation)
    circle(540, 755, 139, coral)
    circle(540, 755, 116, gold)
    circle(540, 755, 17, "0C1424")
    circle(540, 672, 15, "EA4C39", rotation)
    circle(540, 1081, 9, ivory, rotation)
    label(540, 1560, "S I D E    A", 34, ivory, 2)
    # Bottom-aligned bars change height on the beat.
    for n in range(0, end, 50):
        for j in range(21):
            height = int(12 + 66 * abs(sin(j * .68 + n * .033)))
            add(r"{\an1\pos(%d,1680)\p1%s\fscy25\t(0,95,\fscy100)\t(95,500,\fscy25)}"
                "m 0 0 l 12 0 12 %d 0 %d" % (234 + j*30, ink(coral if j % 3 else gold),
                                              height, height), n, n+50)
    return "".join(events)


def backing(path: Path, seconds: int):
    """Build an eight-second seamless loop, then repeat it to the requested length."""
    rate = 24000
    mix = array("f", [0]) * (8 * rate)
    rng = random.Random(17)

    def play(start, length, sound):
        offset = round(start * rate)
        for i in range(round(length * rate)):
            mix[(offset + i) % len(mix)] += sound(i / rate)

    def piano(hz):
        phase = tau * hz
        return lambda t: (.071 * min(1, t*110) * exp(-2.7*t)
                          * sin(phase*t + 1.4*exp(-7*t)*sin(2*phase*t)))

    def bass(hz):
        return lambda t: .21*sin(tau*hz*t)*min(1, t*70)*exp(-3.8*t)*min(1, (.46-t)*50)

    for bar, (root, chord) in enumerate([(41, (57, 60, 64, 67)), (40, (55, 59, 62, 67)),
                                         (38, (53, 57, 60, 64)), (43, (55, 59, 62, 69))]):
        for j, note in enumerate(chord):
            play(bar*2 + .02*j, 2, piano(440 * 2**((note-69)/12)))
        for offset in (0, .75, 1.5):
            play(bar*2 + offset, .46, bass(440 * 2**((root-69)/12)))
        play(bar*2 + 1.25, 1.7, piano(440 * 2**((chord[-1]+12-69)/12)))
    for i in range(16):
        if i % 2 == 0:
            play(.5*i, .38, lambda t: .42*exp(-19*t)*sin(tau*(49*t+2*(1-exp(-58*t)))))
        else:
            play(.5*i, .20, lambda t: exp(-29*t)*(.16*sin(tau*175*t)+.19*rng.uniform(-1, 1)))
        for delay in (0, .27):
            play(.5*i + delay, .08, lambda t: .067*exp(-68*t)*rng.uniform(-1, 1))
    samples = array("h", (int(30800*tanh(2.28*v)) for v in mix))
    if sys.byteorder == "big":
        samples.byteswap()
    with wave.open(str(path), "wb") as wav:
        wav.setparams((1, 2, rate, 0, "NONE", ""))
        for offset in range(0, seconds, 8):
            wav.writeframes(samples[:rate * min(8, seconds-offset)].tobytes())
