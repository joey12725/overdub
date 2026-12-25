"""Mixes the trailer's sound: the game's own music stems, effects, count-in and voice lines.

    python3 tools/trailer/mix.py <shots.json> <stems dir> <sfx dir> <out.wav>

stems: m0..m3 (level 12, one per cassette, 1x), m0x/m2x/m3x (2x), b0..b3/b1x (level 11), from stems.gd.
sfx: N.wav + N.log pairs from capture.gd --audio. Times are trailer beats (0.5 s).
The idea of the score is the idea of the game: every take she records adds a voice.
"""
import glob, json, math, sys
import numpy as np
from scipy import signal
from scipy.io import wavfile
from scipy.ndimage import maximum_filter1d, uniform_filter1d

SR, B = 48000, 24000  # samples per beat
END = 200
N = END * B
A = __file__.rsplit("/tools/", 1)[0] + "/assets/audio/"
shots, stems, sfx, out = json.load(open(sys.argv[1])), sys.argv[2], sys.argv[3], sys.argv[4]
rng = np.random.default_rng(4)


def read(path):
    r, x = wavfile.read(path)
    if x.dtype == np.int16:
        x = x / 32768.0
    x = np.asarray(x, np.float64)
    if x.ndim == 1:
        x = np.stack([x, x], 1)
    if r != SR:
        g = math.gcd(r, SR)
        x = signal.resample_poly(x, SR // g, r // g, axis=0)
    return x


def db(v):
    return 10 ** (v / 20)


def filt(x, kind, hz, order=2):
    return signal.sosfilt(signal.butter(order, hz, kind, fs=SR, output="sos"), x, axis=0)


def add(bus, at, x, gain=0.0, fade_in=0.0, fade_out=0.0):
    i = int(at * B)
    x = x[: max(0, N - i)].copy() * db(gain)
    a, b = int(fade_in * B), int(fade_out * B)
    if a:
        x[:a] *= np.linspace(0, 1, a)[:, None]
    if b:
        x[-b:] *= np.linspace(1, 0, b)[:, None]
    bus[i:i + len(x)] += x


def verb(x, secs, mix, lo=250):
    n = int(secs * SR)
    ir = rng.normal(size=(n, 2)) * np.exp(-6.0 * np.arange(n) / n)[:, None]
    ir = filt(filt(ir, "low", 6500), "high", lo)
    ir /= np.sqrt((ir ** 2).sum(0))
    return x + mix * signal.fftconvolve(x, ir, axes=0)[: len(x)]


def env(points):
    """Gain curve in dB from (beat, dB) points."""
    t = np.arange(N) / B
    return db(np.interp(t, [p[0] for p in points], [p[1] for p in points]))[:, None]


OFF = -90
M = {k: read(f"{stems}/{k}.wav") for k in ("m0", "m1", "m2", "m3", "m0x", "m2x", "m3x")}
M = {k: np.pad(v, ((0, max(0, N - len(v))), (0, 0)))[:N] for k, v in M.items()}
E = 0.08


def gate(*spans):
    """(from, to, dB) spans, silent elsewhere, with short ramps."""
    p = [(0, OFF)]
    for a, b, g in spans:
        p += [(a, OFF), (a + E, g), (b - E, g), (b, OFF)]
    return env(p + [(END, OFF)])


# cassette 1 lead · 2 chords · 3 bass · 4 kit
music = np.zeros((N, 2))
music += filt(M["m1"], "low", 1400) * env([(0, OFF), (2, -30), (8, -9), (33, -9), (36, -14), (37, OFF), (END, OFF)])
music += M["m0"] * env([(0, OFF), (12, OFF), (14, -8), (32, -8), (33, OFF), (END, OFF)])
music += M["m0"] * gate((44, 56, 0), (60, 78, -2), (80, 108, -1), (168, 196, 0))
music += M["m1"] * gate((60, 78, -2), (86, 108, -2), (112, 136, -3), (156, 180, -2), (180, 197, -4))
music += M["m2"] * gate((64, 78, -1), (92, 108, 0), (168, 180, 0))
music += M["m3"] * gate((99, 108, 2), (168, 180, 2))
music += M["m0x"] * gate((112, 136, -2), (156, 168, -1))
music += M["m2x"] * gate((112, 136, 0), (156, 168, 0))
music += M["m3x"] * gate((112, 136, 2), (156, 167.5, 2))

# The Archivist's own piece, a semitone up, into the trailer's key.
boss = np.zeros((N, 2))
for k, g, a in (("b0", 0, 0), ("b3", -2, 0), ("b1", -3, 8), ("b1x", 2, 15), ("b2", -2, 15)):
    x = read(f"{stems}/{k}.wav")[: 20 * B]
    add(boss, 136 + a, x[a * B:], g, 0.05, 0.1)
music += boss * db(1)

# Kit samples: pulse under act 2 and 3, fills, rolls and booms.
s = lambda n: read(A + n + ".wav")
kick, snare, clap, hat, tom = s("drums/kick_v0"), s("drums/snare_v0"), s("drums/clap_v0"), s("drums/hat_closed_v0"), s("drums/tom_v0")
hits = np.zeros((N, 2))
for b in range(44, 56, 2):
    add(hits, b, kick, -8)
for b in list(range(60, 77)) + list(range(80, 99)):
    add(hits, b, kick, -8 if b % 2 == 0 else -13)
    add(hits, b + 0.5, hat, -17)
for b in range(112, 136):
    add(hits, b, kick, -5)
    if b % 2:
        add(hits, b, clap, -9)
for b in range(156, 168):
    add(hits, b, kick, -4)
for b in range(168, 180, 2):
    add(hits, b, kick, -4)
for b in (170, 174, 178):
    add(hits, b, snare, -7)
for i, b in enumerate(np.arange(78, 80, 0.25)):
    add(hits, b, tom if i % 2 == 0 else snare, -14 + i)
for i, b in enumerate(np.concatenate([np.arange(153, 155, 0.5), np.arange(155, 156, 0.25), np.arange(164, 166, 0.5), np.arange(166, 167, 0.25), np.arange(167, 168, 0.125)])):
    add(hits, b, snare, -16 + 9 * ((b - 153) / 3 if b < 156 else (b - 164) / 4))
for i, w in enumerate(("five", "six", "seven", "eight")):
    add(hits, 40 + i, hat, -8)
    add(hits, 40 + i, s("sfx/switch_click_v0"), -6)


def boom(at, gain=0.0, secs=2.6):
    t = np.arange(int(secs * SR)) / SR
    f = 38 + 70 * np.exp(-t * 14)
    x = np.sin(2 * np.pi * np.cumsum(f) / SR) * np.exp(-t * 2.4)
    x = np.tanh(x * 1.8)
    x += 0.35 * filt(rng.normal(size=len(t)), "low", 900) * np.exp(-t * 9)
    add(hits, at, np.stack([x, x], 1) * 0.55, gain)


def riser(at, beats, gain=0.0):
    n = int(beats * B)
    u = np.linspace(0, 1, n)
    f = 160 * 2 ** (u * 3.2)
    tone = signal.sawtooth(2 * np.pi * np.cumsum(f) / SR) * 0.12
    noise = rng.normal(size=(n, 2)) * 0.22
    noise = filt(noise, "high", 1200)
    x = (noise + tone[:, None]) * (u ** 2.6)[:, None]
    add(hits, at, x, gain)


for b, g in ((2, -8), (12, -7), (21, -6), (44, -3), (80, -2), (112, 0), (136, 1), (151, -1), (156, 0), (168, 1), (180, 2)):
    boom(b, g)
for b in (84, 91, 97.6):
    boom(b, -7, 1.4)
riser(108, 4, -5); riser(152, 4, -5); riser(164, 4, -3); riser(9, 3, -14); riser(177, 3, -7)
add(hits, 36.9, s("sfx/tape_stop_60"), 0)
add(hits, 38.6, s("sfx/switch_click_v0"), 2)
add(hits, 39.3, s("ui/ui_click_v0"), 2)
add(hits, 107.9, s("sfx/tape_stop_60"), -2)
add(hits, 135.8, s("sfx/tape_stop_66"), -1)
add(hits, 180, s("sfx/objective_shimmer_v0"), -2)

# Tape hiss in the opening; the rewind is the take's own sound, backwards and faster.
hiss = filt(rng.normal(size=(N, 2)), "high", 2500) * 0.012
hiss *= env([(0, -4), (2, 0), (36, -6), (40, -10), (44, OFF), (END, OFF)])
fx = np.zeros((N, 2))
for log in sorted(glob.glob(sfx + "/*.log")):
    snd = read(log[:-4] + ".wav")
    for line in open(log):
        p = line.split()
        if not p or p[0] != "mark":
            continue
        sh = next((q for q in shots if q["name"] == p[1]), None)
        if sh is None:
            continue
        i = int(int(p[2]) / 60 * SR)
        x = snd[i:i + int(sh["len"] * B)]
        quiet = {"open": -8, "machine": -14, "four_job": -10, "count_one": -8, "boss_reveal": -8, "boss_moxie": -8}.get(p[1], 0)
        add(fx, sh["at"], x, quiet, 0.04, 0.12)
seg = (music + fx)[44 * B:56 * B][::-1]
fast = signal.resample(seg, 4 * B)
add(fx, 56, filt(fast, "high", 350) * 1.0, -4, 0.05, 0.1)
add(fx, 59.2, s("sfx/reverse_swell_60"), -4)

# Voices.
V = A + "voice/elevenlabs/"
voice = np.zeros((N, 2))
LINES = [
    (3, "moxie/l01_intro_04", 0), (12.6, "moxie/l09_intro_01", 1.17), (21.2, "tolly/l04_intro_03", 0),
    (30.3, "moxie/l04_intro_04", 0), (33.4, "tolly/l04_intro_05", 0), (70, "moxie/l03_outro_01", 0),
    (84.3, "moxie/bark_death_03", 0), (95.4, "moxie/bark_lasttape_01", 0), (136.8, "archivist/l11_intro_01", 0),
    (145, "moxie/l11_intro_03", 0), (169, "moxie/l12_outro_01", 0), (188, "tolly/stinger_01", 0),
]
for at, f, trim in LINES:
    x = read(V + f + ".wav")[int(trim * SR):]
    x = filt(x, "high", 90)
    x = x / np.sqrt((x[np.abs(x).max(1) > 0.03] ** 2).mean()) * db(-17)
    x = np.tanh(x * 1.4) / 1.4
    if f.startswith("archivist"):
        x = verb(np.pad(x, ((0, SR), (0, 0))), 2.2, 0.35)
    add(voice, at, x, 1.5)
for i, w in enumerate(("five", "six", "seven", "eight")):
    x = read(f"{V}count/count_{w}_called_1.wav")
    pad = np.argmax(np.abs(x).max(1) > 0.05)  # the shout lands on the beat
    x = x[pad:]
    add(voice, 40 + i, x / np.abs(x).max(), -5)
voice = verb(voice, 0.9, 0.09)

# Duck everything under speech; the kick pumps the music a little.
lev = maximum_filter1d(np.abs(voice).max(1), int(0.8 * SR))
duck = uniform_filter1d((lev > 0.02).astype(float), int(0.18 * SR))[:, None]
music = verb(music, 1.8, 0.14)
music *= db(-12 * duck)
fx = verb(fx, 0.8, 0.08) * db(-11 * duck)
hits *= db(-9 * duck)
print("rms dB  music %.1f  fx %.1f  hits %.1f  voice %.1f" % tuple(20 * np.log10(np.sqrt((q[np.abs(q).max(1) > 1e-3] ** 2).mean())) for q in (music, fx, hits, voice)))
mix = music * db(MG := 0.5) + fx * db(-1.5) + hits * db(-5.5) + voice + hiss

# Glue and a look-ahead limiter at -1 dBFS.
mix = filt(mix, "high", 28)
mix *= env([(0, 0), (197, 0), (199.8, OFF), (END, OFF)])
g = db(float(sys.argv[5]) if len(sys.argv) > 5 else 1.5)
mix *= g
peak = maximum_filter1d(np.abs(mix).max(1), 480)
red = np.minimum(1.0, db(-1.2) / np.maximum(peak, 1e-9))
red = uniform_filter1d(-maximum_filter1d(-red, 960), 960)
mix *= red[:, None]
bed = (music * db(MG) + fx * db(-1.5) + hits * db(-5.5)) * g
r = lambda q: 20 * np.log10(np.sqrt((q ** 2).mean()) + 1e-9)
for at, f, trim in LINES:
    n0, n1 = int(at * B), int(at * B) + int((len(read(V + f + ".wav")) / SR - trim) * SR)
    print("  %-26s ends beat %6.1f  speech %5.1f  bed %5.1f" % (f, n1 / B, r(voice[n0:n1] * g), r(bed[n0:n1])))
print("  sections " + " ".join("%d:%.0f" % (b, r(mix[b * B:(b + 8) * B])) for b in range(0, END, 8)))
print("limiter max %.1f dB" % (20 * np.log10(red.min())))
wavfile.write(out, SR, np.clip(mix, -0.98, 0.98).astype(np.float32))
