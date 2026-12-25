"""The trailer's edit: one beat = 0.5 s. Every shot is real gameplay rendered by capture.gd.

    python3 tools/trailer/timeline.py > shots.json

shot(at, length, name, level, from, cam, ...): `at` is the trailer beat, `from` the level's master beat.
A camera key is (level beat, x, y, view size, yaw, pitch, fov).
"""
import json

FPS = 30
BPM = 120
END = 200
SHOTS = []


def shot(at, length, name, level, start, cam=None, rate=1.0, **kw):
    s = dict(at=at, len=length, name=name, level=level, rate=rate, **{"from": start}, to=start + length * rate)
    if cam:
        s["cam"] = cam
    s.update(kw)
    SHOTS.append(s)


def rec(take):
    return dict(mode="record", take=take)


L1, L2, L3, L4 = "01-soft-open", "02-hit-harder", "03-hold-the-door", "04-second-opinion"
L5, L6, L8, L9 = "05-dead-air", "06-crossfire", "08-loop-pedal", "09-rewind"
L10, L11, L12 = "10-heavy-rotation", "11-the-archivist", "12-master-tape"

# ── Act 1: a job for four, a crew of one ──
shot(2, 10, "open", L1, 14, [(14, 8, 4, 17, 20, 38, 35), (24, 9, 4, 4.2, 52, 12, 35)], height=0.8, **rec(0))
shot(12, 9, "machine", L12, 0.5, [(0.5, 19, 5, 10, 62, 20, 38), (2.75, 20.6, 5, 4.2, 24, 10, 38)], rate=0.25, height=1.2, **rec(0))
shot(21, 9, "four_job", L4, 0, [(0, 9.5, 4.5, 8, 15, 22, 38), (2.25, 9.5, 4.2, 5, 50, 14, 38)], rate=0.25, height=0.6, **rec(0))
shot(30, 7, "count_one", L1, 14, [(14, 0, 0, 3.4, -80, 6, 32), (21, 0, 0, 1.9, -45, 4, 32)], track=0, height=1.0, **rec(0))

# ── Act 2: hold the door ──
shot(44, 3, "t1_hud", L3, 1.6, hud=True, **rec(0))
shot(47, 4, "t1_run", L3, 4, [(4, 0.6, 0, 4.6, 20, 16, 42), (6, 0.3, 0, 3.6, 60, 14, 42)], rate=0.5, track=0, height=0.7, **rec(0))
shot(51, 2, "t1_plate", L3, 5.7, [(5.7, 17.6, 6.6, 5, 70, 26, 38), (7.7, 17.8, 6.9, 3, 85, 18, 38)], height=0.6, **rec(0))
shot(53, 3, "t1_gate", L3, 5.7, [(5.7, 7, 10.5, 7, 50, 24, 38), (8.7, 7, 10.5, 5.5, 60, 20, 38)], height=0.7, **rec(0))
shot(60, 4, "t2_hud", L3, 2, hud=True, **rec(1))
shot(64, 6, "t2_fight", L3, 5.5, [(5.5, 6.5, 10.4, 6, 20, 18, 40), (8.5, 8.4, 10.3, 5, 45, 18, 40), (11.5, 12, 10.4, 7, 35, 20, 40)], height=0.7, **rec(1))
shot(70, 7, "t2_stairs", L3, 11.5, [(11.5, 16, 9.5, 7, 35, 24, 38), (18.5, 17, 8.6, 5, 62, 18, 38)], height=0.6, **rec(1))

# ── Act 3: four takes ──
shot(80, 6, "f1", L12, 0, [(0, 2.6, 3, 5.5, 20, 24, 40), (6, 2.4, 2.4, 3.6, 35, 16, 40)], height=0.6, **rec(0))
shot(86, 6, "f2", L12, 0, [(0, 4, 4, 8, 25, 28, 40), (2, 7.6, 3.2, 5.5, 25, 24, 40), (6, 6, 2.4, 5, 35, 20, 40)], height=0.6, **rec(1))
shot(92, 7, "f3", L12, 0.4, [(0.4, 4.5, 4.5, 8, 20, 28, 40), (2.5, 10.5, 4.6, 6.5, 25, 24, 40), (7, 12.4, 2.8, 4.6, 35, 18, 40)], height=0.6, **rec(2))
shot(99, 9, "f4", L12, 0.4, [(0.4, 4.5, 4.5, 8, 20, 28, 40), (3, 12, 4.8, 7, 25, 24, 40), (5, 17.5, 5.4, 7, 45, 20, 40), (9, 18.5, 5.2, 6, 60, 14, 40)], height=0.7, **rec(3))

# ── Act 4: what a crew of you can do ──
shot(112, 4, "loop", L8, 4.2, [(4.2, 5, 2.4, 7, 30, 28, 40), (8.2, 5, 2.4, 5.5, 50, 24, 40)], height=0.6)
shot(116, 4, "reverse", L9, 14, [(14, 5, 3.4, 9, 30, 30, 40), (18, 5.5, 3, 7, 50, 26, 40)], height=0.5)
shot(120, 4, "gang", L4, 2.2, [(2.2, 6.2, 4.6, 4.8, 5, 26, 40), (6.2, 5.8, 4.8, 3.8, 25, 24, 40)], height=0.7)
shot(124, 6, "ghost", L5, 11.3, [(11.3, 7, 6, 5, 25, 20, 40), (13, 7.6, 6, 5.5, 30, 22, 40), (17.3, 15, 6, 8, 45, 26, 40)], height=0.7, **rec(0))
shot(130, 3, "wasps", L10, 3.4, [(3.4, 19, 8, 9, 30, 28, 40), (6.4, 19, 7.5, 7.5, 45, 24, 40)], height=0.6)
shot(133, 3, "crush", L10, 5.8, [(5.8, 9.3, 6.2, 8.5, 15, 48, 40), (8.8, 9, 6.2, 6.5, 30, 44, 40)], height=0.6)
shot(136, 9, "boss_reveal", L11, 0.2, [(0.2, 9.5, 5, 9, 10, 8, 38), (2.45, 9.5, 4.2, 5.5, 45, 6, 38)], rate=0.25, height=1.6)
shot(145, 6, "boss_moxie", L11, 0.05, [(0.05, 0, -0.4, 4.2, 16, 12, 38), (1.55, 0, -0.4, 3.4, 4, 9, 38)], rate=0.25, track=0, height=1.3, **rec(0))
shot(151, 5, "boss_hit", L11, 7, [(7, 9.5, 4, 8, 20, 22, 40), (12, 9.6, 4, 6.5, 55, 18, 40)], height=1.0)
C = [
    ("x_l1", L1, 0.7, 11, 4, 5, 30, 14), ("x_l2", L2, 5.5, 6, 5.5, 6, 40, 20),
    ("x_l8", L8, 13.7, 5, 2.4, 5, 45, 24), ("x_l6", L6, 12.2, 8.6, 3.8, 6, 20, 46),
    ("x_l4", L4, 4.7, 5.6, 5.4, 5, 30, 16), ("x_l12", L12, 2.8, 11.8, 5, 5, 35, 18),
    ("x_l9", L9, 3.1, 13, 8.2, 5, 30, 18), ("x_l10", L10, 6.6, 8.8, 6.4, 5.5, 20, 48),
    ("x_l5", L5, 5.6, 9.5, 2.8, 5, 30, 20), ("x_l11", L11, 11.3, 9.5, 3.6, 7, 30, 18),
    ("x_l3", L3, 7.5, 8.6, 10.4, 5, 60, 18), ("x_smash", L12, 1.2, 8, 4, 5, 40, 20),
]
for i, (n, lv, b, x, y, size, yaw, pitch) in enumerate(C):
    shot(156 + i, 1, n, lv, b, [(b, x, y, size, yaw, pitch, 42), (b + 1, x, y, size * 0.85, yaw + 10, pitch, 42)], height=0.7)
shot(168, 12, "finale", L12, 20, [(20, 18.6, 5.2, 3.2, -62, 9, 40), (24, 18, 5.2, 5.5, -20, 14, 40), (32, 12.2, 4.6, 10.6, 20, 28, 40)], height=1.1)

if __name__ == "__main__":
    print(json.dumps(SHOTS, indent=1))
