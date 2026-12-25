"""Composites the trailer picture: shots + letterbox, captions, subtitles, rewind, count-in, end card.

    python3 tools/trailer/compose.py <shots.json> <frames dir> <fonts dir> <out.mp4> [--from B --to B] [--still B out.jpg]

`fonts dir` holds Inter.ttf and Mono.ttf (ui/theme/fonts converted from woff2). Times are trailer
beats (120 bpm, 30 fps: 15 frames a beat).
"""
import argparse, functools, json, math, os, subprocess
import cv2
import numpy as np
from PIL import Image, ImageDraw, ImageFont

cv2.setNumThreads(1)
ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
ART = ROOT + "/assets/ui/art/"
W, H, FPS, FPB, END = 1920, 1080, 30, 15, 200
BAR = 134
PAPER, INK, GOLD = (246, 238, 220), (20, 17, 15), (255, 210, 63)
TAPE = [(255, 148, 196), (255, 245, 31), (76, 154, 255), (140, 255, 198)]
VOICE = {"MOXIE": GOLD, "TOLLIVER": (143, 216, 160), "ARCHIVIST": (201, 140, 255)}

# (at, length, text, size): big centred words
CARDS = [
    (21.5, 5.5, "A JOB FOR FOUR.", 150), (34.2, 2.8, "A CREW OF ONE.", 120),
    (77, 3, "NOW DO IT WITH FOUR OF YOU.", 104),
    (108.2, 3.8, "EVERY TAKE HOLDS A DOOR\nFOR THE NEXT ONE.", 104),
    (156, 4, "TWELVE LEVELS.", 160), (160, 4, "FOUR CASSETTES.", 160), (164, 4, "ONE MOXIE.", 160),
]
# (at, length, tape or -1, chip, text): stickers in the lower left
STICKERS = [
    (44.2, 2.8, 0, "REC", "RECORD YOURSELF."),
    (49.0, 7.0, 0, "TAKE 1", "HOLDS THE DOOR."),
    (60.2, 3.8, 1, "REC", "RECORD AGAIN. TAKE 1 PLAYS BACK."),
    (64.2, 5.6, 1, "TAKE 2", "WALKS THROUGH IT."),
    (80.2, 3.6, 0, "TAKE 1", "OPENS THE WAY."), (84.0, 2.0, 0, "TAKE 1", "DIES."),
    (86.2, 4.6, 1, "TAKE 2", "SAVES TAKE 1."), (91.0, 1.0, 1, "TAKE 2", "DIES."),
    (92.2, 5.7, 2, "TAKE 3", "SAVES TAKE 2."), (98.0, 1.0, 2, "TAKE 3", "DIES."),
    (99.2, 8.6, 3, "TAKE 4", "SAVES EVERYONE."),
    (112.1, 3.8, 2, "REPEAT", "LOOP YOURSELF."), (116.1, 3.8, 0, "REVERSE", "RUN YOURSELF BACKWARDS."),
    (120.1, 3.8, 1, "COMBINE", "GANG UP ON THEM."), (124.1, 5.8, 0, "DIE", "YOUR TAPE KEEPS ROLLING."),
    (130.1, 2.8, 3, "0.5\u00d7 1\u00d7 2\u00d7 4\u00d7", "FOUR TAPE SPEEDS."), (133.1, 2.8, 0, "BAIT", "SPRING THE TRAP ON THEM."),
]
# (at, length, who, line): every voice line is from the game's own story
SUBS = [
    (3.0, 8.6, "MOXIE", "Bottom floor, biggest score, back by dinner. Easy money."),
    (12.6, 7.2, "MOXIE", "What's at the bottom? Rumour says time machine."),
    (21.2, 8.6, "TOLLIVER", "This floor needs four people. My four went home. Sensibly."),
    (30.2, 2.9, "MOXIE", "I brought four."), (33.4, 3.4, "TOLLIVER", "...I count one."),
    (70.0, 7.0, "MOXIE", "Take One stood there the whole time and didn't complain once."),
    (84.3, 4.6, "MOXIE", "Meant to do that. For the next me."),
    (95.4, 8.6, "MOXIE", "Four, you're up. No pressure. All the pressure."),
    (136.8, 7.2, "ARCHIVIST", "Everything you commit, I keep. Everything I keep, I have read."),
    (145.0, 5.8, "MOXIE", "Then I'll have to be somebody you haven't filed yet."),
    (169.0, 8.0, "MOXIE", "Listen to that. All four of us. Nobody cut."),
    (188.0, 7.0, "TOLLIVER", "I've drafted a form for you. It has four signature lines."),
]
HITS = [84.0, 90.9, 98.0, 112, 116, 120, 124, 130, 133, 151] + list(range(156, 168)) + [168]


def ease(x):
    x = min(1.0, max(0.0, x))
    return x * x * (3 - 2 * x)


def pop(x):
    """0..1 with a small overshoot."""
    x = min(1.0, max(0.0, x))
    return 1 + 2.2 * (x - 1) ** 3 + 1.2 * (x - 1) ** 2


@functools.lru_cache(None)
def font(name, size):
    f = ImageFont.truetype(os.path.join(ARGS.fonts, name + ".ttf"), size)
    if name == "Inter":
        f.set_variation_by_axes([32, 900])
    return f


def premul(im):
    a = np.asarray(im.convert("RGBA")).astype(np.float32)
    a[..., :3] *= a[..., 3:] / 255.0
    return a


@functools.lru_cache(None)
def text_layer(text, size, color, name="Inter", shadow=True):
    f = font(name, size)
    d = ImageDraw.Draw(Image.new("RGBA", (8, 8)))
    b = d.multiline_textbbox((0, 0), text, font=f, align="center", spacing=size * 0.12)
    p = int(size * 0.35) + 8
    im = Image.new("RGBA", (int(b[2] - b[0]) + 2 * p, int(b[3] - b[1]) + 2 * p))
    at = (p - b[0], p - b[1])
    kw = dict(font=f, align="center", spacing=size * 0.12)
    if shadow:
        sh = Image.new("RGBA", im.size)
        ImageDraw.Draw(sh).multiline_text(at, text, fill=(0, 0, 0, 200), **kw)
        a = cv2.GaussianBlur(np.asarray(sh), (0, 0), size * 0.09 + 1)
        im = Image.fromarray(a)
        o = max(2, size // 22)
        ImageDraw.Draw(im).multiline_text((at[0] + o, at[1] + o), text, fill=(*INK, 255), **kw)
    ImageDraw.Draw(im).multiline_text(at, text, fill=(*color, 255), **kw)
    return premul(im)


@functools.lru_cache(None)
def sticker_layer(tape, chip, text):
    c = TAPE[tape]
    f = font("Inter", 54)
    d = ImageDraw.Draw(Image.new("RGBA", (8, 8)))
    w1, w2 = int(d.textlength(chip, font=f)), int(d.textlength(text, font=f))
    rec = 44 if chip == "REC" else 0
    h, p = 88, 26
    im = Image.new("RGBA", (w1 + w2 + rec + p * 4 + 24, h + 24))
    q = ImageDraw.Draw(im)
    x2 = w1 + rec + p * 2
    q.rounded_rectangle((16, 16, 16 + x2 + w2 + p * 2, 16 + h - 4), 12, fill=(0, 0, 0, 110))
    q.rounded_rectangle((8, 6, 8 + x2 + w2 + p * 2, 6 + h - 2), 12, fill=(*INK, 255), outline=(*c, 255), width=4)
    q.rounded_rectangle((8, 6, 8 + x2, 6 + h - 2), 12, fill=(*c, 255))
    if rec:
        q.ellipse((8 + p - 4, 6 + h / 2 - 17, 8 + p + 28, 6 + h / 2 + 15), fill=(226, 36, 60, 255))
    q.text((8 + p + rec, 6 + h / 2 - 2), chip, font=f, fill=(*INK, 255), anchor="lm")
    q.text((8 + x2 + p, 6 + h / 2 - 2), text, font=f, fill=(*PAPER, 255), anchor="lm")
    return premul(im)


@functools.lru_cache(None)
def sub_layer(who, line):
    f, g = font("Inter", 25), font("Inter", 37)
    g = ImageFont.truetype(os.path.join(ARGS.fonts, "Inter.ttf"), 37)
    g.set_variation_by_axes([32, 600])
    d = ImageDraw.Draw(Image.new("RGBA", (8, 8)))
    w1, w2 = int(d.textlength(who, font=f)), int(d.textlength(line, font=g))
    im = Image.new("RGBA", (w1 + w2 + 76, 60))
    q = ImageDraw.Draw(im)
    q.rounded_rectangle((4, 9, 4 + w1 + 28, 50), 7, fill=(*VOICE[who], 255))
    q.text((18, 30), who, font=f, fill=(*INK, 255), anchor="lm")
    q.text((w1 + 52, 30), line, font=g, fill=(*PAPER, 255), anchor="lm")
    return premul(im)


@functools.lru_cache(None)
def art(path, width):
    im = Image.open(ART + path).convert("RGBA")
    return premul(im.resize((width, width * im.height // im.width), Image.LANCZOS))


def put(img, layer, cx, cy, scale=1.0, alpha=1.0, angle=0.0):
    """Composite a premultiplied layer centred at (cx, cy)."""
    if alpha <= 0.003 or scale <= 0.01:
        return
    h, w = layer.shape[:2]
    if abs(scale - 1) > 1e-3 or angle or cx % 1 or cy % 1:
        r = math.hypot(w, h) * scale / 2 if angle else 0
        hw, hh = int(r or w * scale / 2) + 2, int(r or h * scale / 2) + 2
        ix, iy = int(math.floor(cx)), int(math.floor(cy))
        m = cv2.getRotationMatrix2D((w / 2, h / 2), angle, scale)
        m[0, 2] += hw - w / 2 + cx - ix
        m[1, 2] += hh - h / 2 + cy - iy
        layer = cv2.warpAffine(layer, m, (2 * hw, 2 * hh), flags=cv2.INTER_AREA if scale < 0.6 else cv2.INTER_LINEAR)
        x, y = ix - hw, iy - hh
    else:
        x, y = int(cx - w / 2), int(cy - h / 2)
    h, w = layer.shape[:2]
    x0, y0, x1, y1 = max(0, x), max(0, y), min(W, x + w), min(H, y + h)
    if x1 <= x0 or y1 <= y0:
        return
    l = layer[y0 - y:y1 - y, x0 - x:x1 - x] * alpha
    roi = img[y0:y1, x0:x1]
    roi *= 1 - l[..., 3:] / 255.0
    roi += l[..., :3]


def zoom(img, k, dx=0.0, dy=0.0):
    m = np.float32([[k, 0, W / 2 * (1 - k) + dx], [0, k, H / 2 * (1 - k) + dy]])
    return cv2.warpAffine(img, m, (W, H), flags=cv2.INTER_LINEAR, borderMode=cv2.BORDER_REFLECT)


def load(name, i):
    d = os.path.join(ARGS.frames, name)
    while i > 0 and not os.path.exists(f"{d}/{i:05d}.jpg"):
        i -= 1
    im = cv2.imread(f"{d}/{i:05d}.jpg")
    if im is None:
        im = np.zeros((H, W, 3), np.uint8)
    if im.shape[1] == W and im.shape[0] < H:  # rendered without the letterboxed rows
        p = (H - im.shape[0]) // 2
        im = cv2.copyMakeBorder(im, p, H - im.shape[0] - p, 0, 0, cv2.BORDER_REPLICATE)
    if im.shape[1] != W:
        im = cv2.resize(im, (W, H), interpolation=cv2.INTER_CUBIC)
    return cv2.cvtColor(im, cv2.COLOR_BGR2RGB).astype(np.float32)


def footage(beat):
    for s in SHOTS:
        if s["at"] <= beat + 1e-6 < s["at"] + s["len"]:
            return load(s["name"], int(round((beat - s["at"]) * FPB))), s
    return None, None


def vhs(img, n, amount):
    rng = np.random.default_rng(n)
    out = img.copy()
    rows = np.arange(H)
    sh = np.zeros(H)
    for _ in range(5):
        c, w = rng.integers(0, H), rng.integers(20, 140)
        sh += rng.normal(0, 60) * np.exp(-((rows - c) / w) ** 2)
    sh += 5 * np.sin(rows / 9.0 + n)
    sh = (sh * amount).astype(int)
    for ch, off in ((0, 9), (1, 0), (2, -9)):
        idx = (np.arange(W)[None, :] + sh[:, None] + int(off * amount)) % W
        out[..., ch] = np.take_along_axis(img[..., ch], idx, 1)
    out *= (0.82 + 0.18 * np.cos(rows * math.pi / 2))[:, None, None]
    for _ in range(int(6 * amount)):
        y, h = rng.integers(0, H - 12), rng.integers(2, 9)
        out[y:y + h] = out[y:y + h] * 0.35 + rng.random((h, W, 1)) * 190
    return out


def count_in(beat):
    """Cassette with turning reels and the game's five, six, seven, eight."""
    img = np.zeros((H, W, 3), np.float32)
    k = beat - 40
    glow = math.exp(-(k % 1) * 4)
    yy, xx = np.mgrid[0:H, 0:W].astype(np.float32)
    r = np.exp(-(((xx - W / 2) / 760) ** 2 + ((yy - H / 2) / 460) ** 2))
    img += r[..., None] * np.float32(TAPE[0]) * (0.13 + 0.17 * glow)
    if k >= 0:
        s = pop(k / 0.6)
        cx, cy = W / 2, H / 2
        for sx in (-1, 1):
            put(img, art("ui/cassette_reel.png", 250), cx + sx * 150 * s, cy - 25 * s, s, 1, -beat * 80)
        put(img, art("ui/cassette_shell_red.png", 960), cx, cy, s * (1 + 0.02 * glow))
        put(img, text_layer("TAKE 1", 62, INK, "Inter", False), cx, cy - 188, s)
        n = min(3, int(k))
        put(img, text_layer(str(5 + n), 380, PAPER), cx + 690, cy, 0.75 + 0.25 * pop((k % 1) / 0.3), 1 - 0.75 * ease((k % 1 - 0.5) * 2))
        put(img, text_layer(str(5 + n), 380, PAPER), cx - 690, cy, 0.75 + 0.25 * pop((k % 1) / 0.3), 1 - 0.75 * ease((k % 1 - 0.5) * 2))
    return img


def end_card(beat):
    k = beat - 180
    if not hasattr(end_card, "a"):
        end_card.a = cv2.cvtColor(cv2.imread(ART + "keyart/title_1600x900.png"), cv2.COLOR_BGR2RGB).astype(np.float32)
    z = 1.2 * (1.09 - 0.07 * ease(k / 20))
    m = np.float32([[z, 0, W - 1600 * z], [0, z, (H - 900 * z) * 0.4]])
    img = cv2.warpAffine(end_card.a, m, (W, H), flags=cv2.INTER_CUBIC, borderMode=cv2.BORDER_REPLICATE)
    img += 255 * math.exp(-k * 3)
    x = 440
    put(img, art("logo/overdub_logo_wordmark.png", 780), x, 330, 1.35 - 0.35 * pop(k / 0.7), ease(k / 0.25))
    put(img, text_layer("Be your own backing band.", 50, PAPER), x, 520, 1, ease((k - 2) / 0.7))
    a = ease((k - 4) / 0.7)
    put(img, text_layer("PLAY IT IN YOUR BROWSER", 34, GOLD), x, 680, 1, a)
    put(img, text_layer("overdub.joeyhersh.com", 56, PAPER), x, 742, 0.94 + 0.06 * pop((k - 4) / 0.7), a)
    return img


def frame(n):
    beat = n / FPB
    shot = None
    if beat < 40 or beat >= 44:
        img, shot = footage(beat)
    if beat < 2 or 37 <= beat < 40:
        img = np.zeros((H, W, 3), np.float32)
    elif 40 <= beat < 44:
        img = count_in(beat)
    elif 56 <= beat < 60:
        u = (beat - 56) / 4
        src = 55.9 - (55.9 - 44) * (u * u * 0.6 + u * 0.4)
        img = vhs(footage(src)[0], n, 1.0)
        shot = {"hud": False}
    elif 77 <= beat < 80:
        img = cv2.GaussianBlur(load("t2_stairs", 104), (0, 0), 14) * 0.3
    elif 108 <= beat < 112:
        img = zoom(cv2.GaussianBlur(load("f4", 134), (0, 0), 14), 1 + 0.02 * (beat - 108)) * (0.42 - 0.05 * (beat - 108))
    elif beat >= 180:
        img = end_card(beat)
    if img is None:
        img = np.zeros((H, W, 3), np.float32)

    # Punch on the hits.
    for h in HITS:
        if 0 <= beat - h < 0.8:
            e = math.exp(-(beat - h) * 6)
            sh = 9 * e
            img = zoom(img, 1.012 + 0.045 * e, sh * math.sin(n * 2.4), sh * math.cos(n * 3.1))
            img += 46 * math.exp(-(beat - h) * 10)
            break
    if beat < 6:
        img = img * ease((beat - 2) / 3.5)
    if 12 <= beat < 13:
        img = img * ease((beat - 12) / 0.8 + 0.25)
    if 176 <= beat < 180:
        img = img + 255 * ease((beat - 178.4) / 1.6) ** 2

    # Letterbox; it opens for shots of the real interface.
    def bar_at(b):
        if b >= 180 or 40 <= b < 44:
            return 0.0
        _, s = footage(b)
        return 0.0 if s and s.get("hud") else 1.0
    edge = sum(bar_at(beat + d) for d in (-0.4, -0.2, 0, 0.2, 0.4)) / 5
    if beat < 12:
        edge = 1.0
    bar = int(round(BAR * ease(edge)))
    hud = bar < BAR * 0.5

    for at, ln, text, size in CARDS:
        if at <= beat < at + ln:
            k, out = beat - at, at + ln - beat
            put(img, text_layer(text, size, PAPER), W / 2, H / 2 - 10 + (250 if text.startswith("A CREW") else 0), (1.18 - 0.18 * pop(k / 0.45)) + 0.012 * k, ease(k / 0.2) * ease(out / 0.25))
    if 56 <= beat < 60:
        if int(beat * 4) % 4 != 3:
            put(img, text_layer("\u25c0\u25c0 REWIND", 120, PAPER, "Mono"), W / 2, H / 2)
    if bar > 0:
        img[:bar] = 0
        img[H - bar:] = 0
    for at, ln, tape, chip, text in STICKERS:
        if at <= beat < at + ln:
            k, out = beat - at, at + ln - beat
            l = sticker_layer(tape, chip, text)
            y = 250 if hud else H - BAR - 82
            x = 84 + l.shape[1] / 2 if not hud else W / 2
            put(img, l, x - 70 * (1 - pop(k / 0.35)), y, 1.0, ease(k / 0.18) * ease(out / 0.18))
    for at, ln, who, line in SUBS:
        if at <= beat < at + ln:
            k, out = beat - at, at + ln - beat
            if beat >= 180:
                img[H - 130:] *= 1 - 0.75 * ease(k / 0.3) * ease(out / 0.3) * np.linspace(0, 1, 130)[:, None, None] ** 0.5
            put(img, sub_layer(who, line), W / 2, H - BAR / 2, 1, ease(k / 0.3) * ease(out / 0.3))
    # A little grain; fade out.
    g = np.random.default_rng(n).normal(0, 3.0, (H // 2, W // 2)).astype(np.float32)
    img = img + cv2.resize(g, (W, H), interpolation=cv2.INTER_LINEAR)[..., None] * (beat < 180)
    if beat > 198:
        img = img * (1 - ease((beat - 198) / 1.6))
    return np.clip(img, 0, 255).astype(np.uint8)


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("shots"); p.add_argument("frames"); p.add_argument("fonts"); p.add_argument("out")
    p.add_argument("--from", dest="a", type=float, default=0)
    p.add_argument("--to", dest="b", type=float, default=END)
    p.add_argument("--stills", default="")
    ARGS = p.parse_args()
    SHOTS = json.load(open(ARGS.shots))
    if ARGS.stills:
        ims = [Image.fromarray(frame(int(float(b) * FPB))).resize((640, 360)) for b in ARGS.stills.split(",")]
        sheet = Image.new("RGB", (640 * 3, 360 * ((len(ims) + 2) // 3)))
        for i, im in enumerate(ims):
            sheet.paste(im, (i % 3 * 640, i // 3 * 360))
        sheet.save(ARGS.out, quality=90)
    else:
        ff = subprocess.Popen(["ffmpeg", "-y", "-v", "error", "-f", "rawvideo", "-pix_fmt", "rgb24", "-s", f"{W}x{H}", "-r", str(FPS),
                               "-i", "-", "-c:v", "libx264", "-preset", "veryfast", "-crf", "10", "-pix_fmt", "yuv420p", ARGS.out], stdin=subprocess.PIPE)
        for n in range(int(ARGS.a * FPB), int(ARGS.b * FPB)):
            ff.stdin.write(frame(n).tobytes())
        ff.stdin.close()
        ff.wait()
