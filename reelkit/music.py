#!/usr/bin/env python3
"""Original emotional / motivational cinematic bed + sound effects (no copyrighted material).

usage: python3 music.py out.wav seconds events.json seed
events.json: {"sections":[t,...], "pops":[t,...], "impact":[t,...], "clicks":[t,...]}
Writes out.wav (music bed) and out.sfx.wav (sound effects, mixed separately so they are not ducked).
Style follows Rohit's reference: ~110-120 BPM, minor key, piano motif + warm strings + soft hip-hop drums,
big reverb, sub "boom" hits and risers at section changes.
"""
import sys, json, numpy as np, wave
from scipy.signal import fftconvolve, butter, sosfilt

SR = 44100
out, dur = sys.argv[1], float(sys.argv[2])
ev = json.load(open(sys.argv[3])) if len(sys.argv) > 3 and sys.argv[3].endswith(".json") else {"sections": []}
seed = int(sys.argv[4]) if len(sys.argv) > 4 else 1
rng = np.random.default_rng(seed)
n = int(SR * (dur + 1))

def T(d): return np.arange(int(SR * d)) / SR
def lp(x, f, order=2): return sosfilt(butter(order, f, "low", fs=SR, output="sos"), x)
def hp(x, f, order=2): return sosfilt(butter(order, f, "high", fs=SR, output="sos"), x)
def bp(x, lo, hi): return sosfilt(butter(2, [lo, hi], "band", fs=SR, output="sos"), x)

class Bus:
    def __init__(s): s.L = np.zeros(n); s.R = np.zeros(n)
    def add(s, sig, t, pan=0.0, g=1.0):
        i = int(t * SR)
        if i >= n or len(sig) == 0: return
        if i < 0: sig = sig[-i:]; i = 0
        e = min(n, i + len(sig)); x = sig[:e - i] * g
        s.L[i:e] += x * np.sqrt(0.5 * (1 - pan)) * 1.414; s.R[i:e] += x * np.sqrt(0.5 * (1 + pan)) * 1.414

def reverb(x, secs=2.2, damp=2500, seedv=0):
    r = np.random.default_rng(seedv); t = T(secs)
    ir = r.standard_normal(len(t)) * np.exp(-t * 6.9 / secs); ir = lp(ir, damp); ir[:int(0.012 * SR)] = 0
    ir /= np.sqrt((ir ** 2).sum())
    return fftconvolve(x, ir)[:len(x)]

# ---- key/tempo variety by seed (all minor, emotional)
keys = [51, 49, 53, 50, 48, 52]            # MIDI root (Eb3, C#3, F3, D3, C3, E3)
root = keys[seed % len(keys)]
BPM = [116, 112, 120, 108][seed % 4]; beat = 60 / BPM; bar = 4 * beat
def hz(m): return 440 * 2 ** ((m - 69) / 12)
# i - VI - III - VII  (emotional pop/cinematic progression) and variants
progs = [[0, -4, 3, -2], [0, -4, -2, 3], [0, 3, -2, -4], [0, -2, -4, -5]]
prog = progs[(seed // 2) % len(progs)]
minor = [0, 3, 7]; major = [0, 4, 7]
def chord(deg):
    q = minor if deg in (0, 5, -7) else major
    return [root + deg + x for x in q]

def piano(f, d=2.2, v=0.25, bright=1.0):
    t = T(d); s = np.zeros_like(t)
    for k, a in enumerate([1, 0.55, 0.3, 0.16, 0.08, 0.04], 1):
        s += a * np.sin(2 * np.pi * f * k * t * (1 + 0.0007 * k * k)) * np.exp(-t * (1.6 + k * 0.9 / bright))
    s += 0.15 * np.sin(2 * np.pi * f * t) * np.exp(-t * 0.6)
    hammer = rng.standard_normal(int(0.01 * SR)) * np.linspace(1, 0, int(0.01 * SR)) * 0.05
    s[:len(hammer)] += hammer
    return s * np.minimum(1, t / 0.003) * v

def strings(notes, d, v=0.05):
    t = T(d); s = np.zeros_like(t)
    for m in notes:
        f = hz(m)
        for det in (-0.18, 0, 0.21):
            vib = 1 + 0.003 * np.sin(2 * np.pi * 5.2 * t + rng.uniform(0, 6))
            ph = np.cumsum(2 * np.pi * f * (1 + det / 100) * vib) / SR
            s += (2 * ((ph / (2 * np.pi)) % 1) - 1)
    s = lp(s, 2200, 4)
    env = np.minimum(1, t / 1.2) * np.minimum(1, (d - t) / 0.8)
    return s * env * v / len(notes)

def sub(f, d, v=0.5):
    t = T(d); return np.sin(2 * np.pi * f * t) * np.minimum(1, t / 0.02) * np.exp(-t * 0.9) * v

def kick(v=0.75):
    t = T(0.45); fr = 45 + 120 * np.exp(-t * 28)
    return (np.sin(2 * np.pi * np.cumsum(fr) / SR) * np.exp(-t * 7) + 0.1 * np.exp(-t * 200) * rng.standard_normal(len(t))) * v

def clap(v=0.28):
    t = T(0.35); nz = bp(rng.standard_normal(len(t)), 900, 5000)
    env = np.zeros_like(t)
    for o in (0, 0.011, 0.022): env += np.exp(-np.maximum(0, t - o) * 40) * (t >= o)
    return nz * env * v

def hat(v=0.06, op=False):
    t = T(0.25 if op else 0.07); nz = hp(rng.standard_normal(len(t)), 7000)
    return nz * np.exp(-t * (14 if op else 70)) * v

def riser(d=1.6, v=0.12):
    t = T(d); nz = rng.standard_normal(len(t)); out = np.zeros_like(t); seg = int(SR * 0.05)
    for i in range(0, len(t), seg):
        f = 400 + 7000 * (i / len(t)) ** 2
        out[i:i + seg] = bp(nz[i:i + seg], max(100, f * 0.7), min(SR / 2 - 100, f * 1.3))
    return out * (t / d) ** 2.5 * v

def boom(v=0.9):
    t = T(3.0); body = np.sin(2 * np.pi * np.cumsum(30 + 50 * np.exp(-t * 8)) / SR) * np.exp(-t * 1.2)
    nz = lp(rng.standard_normal(len(t)), 300) * np.exp(-t * 3) * 0.5
    return (body + nz) * v

def braam(f0, v=0.25):
    t = T(2.5); s = np.zeros_like(t)
    for m in (0, 12, 7):
        ph = np.cumsum(2 * np.pi * f0 * 2 ** (m / 12) * np.ones_like(t)) / SR
        s += 2 * ((ph / (2 * np.pi)) % 1) - 1
    s = lp(s, 900, 4); return s * np.exp(-t * 1.1) * np.minimum(1, t / 0.03) * v

def whoosh(v=0.16):
    d = 0.55; t = T(d); nz = rng.standard_normal(len(t)); out = np.zeros_like(t); seg = int(SR * 0.025)
    for i in range(0, len(t), seg):
        x = i / len(t); f = 300 + 5000 * np.sin(np.pi * x)
        out[i:i + seg] = bp(nz[i:i + seg], f * 0.6, min(SR / 2 - 100, f * 1.4))
    return out * np.sin(np.pi * t / d) ** 1.5 * v

def pop(v=0.22):
    t = T(0.09); f = 900 * np.exp(-t * 18) + 380
    return np.sin(2 * np.pi * np.cumsum(f) / SR) * np.exp(-t * 45) * v

def click(v=0.2):
    t = T(0.03); return hp(rng.standard_normal(len(t)), 2000) * np.exp(-t * 300) * v

def impact(v=0.6):
    return boom(v) + np.concatenate([hp(rng.standard_normal(int(0.4 * SR)), 1500) * np.exp(-T(0.4) * 9) * 0.25, np.zeros(int(2.6 * SR))])

music = Bus(); drums = Bus(); fx = Bus(); wet = Bus()
nbars = int(dur / bar) + 2
intro_bars = 1
motif_pat = [[2, 1, 0, 1, 2, 1, 0, 1], [2, 0, 1, 2, 3, 2, 1, 0], [0, 1, 2, 3, 2, 1, 2, 1]][seed % 3]
for b in range(nbars):
    t0 = b * bar; deg = prog[b % 4]; ch = chord(deg)
    voic = [ch[0] + 12, ch[1] + 12, ch[2] + 12, ch[0] + 24]
    # piano arpeggio motif (8th notes), louder accent on downbeat
    for i, idx in enumerate(motif_pat):
        m = voic[idx % 4]
        sig = piano(hz(m), 2.0, 0.14 if i % 4 == 0 else 0.10, 1.0)
        music.add(sig, t0 + i * beat / 2, pan=-0.25 if i % 2 else 0.25)
        wet.add(sig * 0.9, t0 + i * beat / 2)
    # left hand
    music.add(piano(hz(ch[0] - 12), 3.5, 0.16, 0.7), t0); wet.add(piano(hz(ch[0] - 12), 3.5, 0.1, 0.7), t0)
    # strings pad
    st = strings([ch[0], ch[1] + 12, ch[2], ch[0] + 12], bar + 1.0, 0.07 if b >= intro_bars else 0.05)
    music.add(st, t0); wet.add(st * 0.6, t0)
    # sub bass
    music.add(sub(hz(ch[0] - 24), bar, 0.42), t0); music.add(sub(hz(ch[0] - 24), beat * 1.5, 0.3), t0 + 2.5 * beat)
    # melody on top every 2nd bar after intro
    if b >= intro_bars + 1 and b % 2 == 1:
        mel = [voic[3] + 0, voic[2] + 12, voic[1] + 12, voic[2] + 12]
        for j, m in enumerate(mel):
            sig = piano(hz(m), 1.8, 0.08, 1.3); music.add(sig, t0 + j * beat + beat / 2, pan=0.1); wet.add(sig, t0 + j * beat + beat / 2)
    if b >= intro_bars:
        for q in range(4):
            tq = t0 + q * beat
            if q == 0 or (q == 2 and b % 2 == 0): drums.add(kick(), tq)
            if q == 2 and b % 2 == 1: drums.add(kick(0.55), tq + beat / 2)
            if q in (1, 3): drums.add(clap(), tq); wet.add(clap(0.2), tq)
            for h in range(4):
                if h % 2 == 0 or rng.random() < 0.5: drums.add(hat(0.05 if h % 2 else 0.065), tq + h * beat / 4, pan=0.35)
        if b % 4 == 3: drums.add(hat(0.07, True), t0 + 3.5 * beat, pan=-0.3)

secs = ev.get("sections", [])
for i, s in enumerate(secs):
    if s > 0.6:
        fx.add(riser(1.4, 0.10), s - 1.4); fx.add(whoosh(0.16), s - 0.28); fx.add(boom(0.55), s)
for s in ev.get("impact", []):
    fx.add(impact(0.7), s); fx.add(braam(hz(root - 24), 0.22), s)
for s in ev.get("pops", []): fx.add(pop(0.2), s)
for s in ev.get("clicks", []): fx.add(click(0.25), s)

# ducking pump on music under each kick (subtle)
pump = np.ones(n)
for b in range(nbars):
    for q in range(4):
        i = int((b * bar + q * beat) * SR)
        if i < n:
            L = min(n - i, int(beat * SR)); tt = np.arange(L) / SR
            pump[i:i + L] = np.minimum(pump[i:i + L], 1 - 0.25 * np.exp(-tt * 9))
rvL = reverb(wet.L, 2.6, 3000, 1); rvR = reverb(wet.R, 2.6, 3000, 2)
L = (music.L * pump + drums.L + rvL * 0.55); R = (music.R * pump + drums.R + rvR * 0.55)
mx = np.stack([L, R], 1)
fi = int(SR * 0.3); mx[:fi] *= np.linspace(0, 1, fi)[:, None]
endi = int(dur * SR); fo = int(SR * 2.2)
mx[max(0, endi - fo):endi] *= np.linspace(1, 0, min(fo, endi))[:, None]; mx[endi:] = 0
mx = np.tanh(mx / max(1e-9, np.abs(mx).max()) * 1.4) / np.tanh(1.4) * 0.9
fxm = np.stack([fx.L + reverb(fx.L, 1.2, 4000, 3) * 0.3, fx.R + reverb(fx.R, 1.2, 4000, 4) * 0.3], 1)
fxm = fxm / max(1e-9, np.abs(fxm).max()) * 0.85 if np.abs(fxm).max() > 0 else fxm
def write(p, a):
    with wave.open(p, "w") as w:
        w.setnchannels(2); w.setsampwidth(2); w.setframerate(SR); w.writeframes((a[:endi] * 32767).astype(np.int16).tobytes())
write(out, mx); write(out.replace(".wav", ".sfx.wav"), fxm)
