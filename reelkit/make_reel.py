#!/usr/bin/env python3
"""Make an attractive 9:16 Instagram reel from Rohit's voice recording + a JSON spec.

Usage:  python3 make_reel.py spec.json

spec.json:
{
  "voice": "/path/to/recording.opus",          # Rohit's WhatsApp voice note
  "script": "full script text exactly as sent to Rohit",
  "out": "/path/to/output.mp4",
  "badge": "BREAKING NEWS",                     # or "BNS UPDATE", "LAW TIP", "आज का कानून" ...
  "lower_third": ["मुकेश मल्होत्रा बनाम रामनिवास रावत", "Supreme Court • 09.12.2026"],   # or null
  "music_seed": 1,                              # change daily for variety (1..99)
  "sections": [                                 # first section must start at the beginning
    {"at": "नमस्कार", "photo": "assets/photos/supreme-court-building.jpg",
     "card": [["आज की ताज़ा खबर","kicker"],["सुप्रीम कोर्ट का","title"],["बड़ा फैसला","title"]]},
    {"at": "मध्य प्रदेश की", "photo": "https://images.unsplash.com/photo-...", "card": [...]}
  ]
}
card line styles: kicker (small red), title (big dark), accent (big red), green (big green),
                  body (medium dark), handle (@rohit_tec_legal in red)
"at": a few words copied exactly from the script where that section starts.
"""
import sys, os, json, math, re, subprocess, wave, difflib, hashlib, random
import numpy as np
from PIL import Image, ImageDraw, ImageFont, ImageFilter, ImageEnhance

HERE = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.dirname(HERE)
W, H, FPS = 1080, 1920, 30
FD = "/tmp/fonts/NotoSansDevanagari/full/ttf/NotoSansDevanagari-"
PP = "/usr/share/fonts/truetype/google-fonts/Poppins-"
DJ = "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf"
NAVY = (10, 18, 42); GOLD = (240, 190, 70); WHITE = (250, 250, 245); RED = (232, 72, 62)
DARK = (15, 20, 40); GREEN = (30, 140, 70); MUTED = (190, 198, 220); YEL = (255, 222, 60)

def fdev(w, s): return ImageFont.truetype(FD + w + ".ttf", s, layout_engine=ImageFont.Layout.RAQM)
def fpop(w, s):
    path = PP + w + ".ttf"
    return ImageFont.truetype(path if os.path.exists(path) else DJ, s)

def run(cmd): subprocess.run(cmd, shell=True, check=True)

# ---------------------------------------------------------------- audio prep
def load_voice(src, work):
    run(f'ffmpeg -loglevel error -y -i "{src}" -ac 1 -ar 48000 "{work}/mono.wav"')
    w = wave.open(f"{work}/mono.wav"); sr = w.getframerate()
    a = np.frombuffer(w.readframes(w.getnframes()), dtype=np.int16)
    return a, sr

def transcribe(work):
    run(f'ffmpeg -loglevel error -y -i "{work}/mono.wav" -ar 16000 -f f32le "{work}/a16.raw"')
    from faster_whisper import WhisperModel
    a = np.fromfile(f"{work}/a16.raw", dtype=np.float32)
    m = WhisperModel("medium", device="cpu", compute_type="int8")
    segs, _ = m.transcribe(a, language="hi", word_timestamps=True, beam_size=5)
    words = []
    for s in segs:
        for w in s.words:
            words.append((w.start, w.end, w.word.strip()))
    return words

def align(script_words, wh):
    """map each script word -> (start,end) using char-level matching against whisper words"""
    def norm(s): return re.sub(r"[^ऀ-ॿ0-9a-zA-Z]", "", s)
    sc, sc_idx = "", []
    for i, w in enumerate(script_words):
        n = norm(w); sc += n; sc_idx += [i] * len(n)
    wc, wc_t = "", []
    for (a, b, w) in wh:
        n = norm(w)
        for k in range(len(n)):
            wc_t.append(a + (b - a) * k / max(1, len(n)));
        wc += n
    times = [None] * len(script_words)
    sm = difflib.SequenceMatcher(None, sc, wc, autojunk=False)
    for blk in sm.get_matching_blocks():
        for k in range(blk.size):
            i = sc_idx[blk.a + k]; t = wc_t[blk.b + k]
            if times[i] is None: times[i] = [t, t]
            else: times[i][1] = t
    # interpolate gaps
    known = [i for i, t in enumerate(times) if t]
    total = wh[-1][1] if wh else 1.0
    for i in range(len(times)):
        if times[i] is None:
            prv = max([k for k in known if k < i], default=None); nxt = min([k for k in known if k > i], default=None)
            t0 = times[prv][1] if prv is not None else 0.0
            t1 = times[nxt][0] if nxt is not None else total
            lo = prv if prv is not None else -1; hi = nxt if nxt is not None else len(times)
            fr = (i - lo) / (hi - lo); t = t0 + (t1 - t0) * fr
            times[i] = [t, t + 0.2]
    for i in range(len(times)):
        times[i][1] = max(times[i][1] + 0.12, times[i][0] + 0.18)
    return times

def tighten(a, sr, work, sentence_end_times):
    """shorten pauses/hesitations; returns new audio and time-mapping fn"""
    log = subprocess.run(f'ffmpeg -i "{work}/mono.wav" -af silencedetect=n=-38dB:d=0.22 -f null -',
                         shell=True, capture_output=True, text=True).stderr
    st = [float(x) for x in re.findall(r"silence_start: ([\d.]+)", log)]
    en = [float(x) for x in re.findall(r"silence_end: ([\d.]+)", log)]
    sil = []
    for s, e in zip(st, en):
        if sil and s - sil[-1][1] < 0.05: sil[-1] = (sil[-1][0], e)
        else: sil.append((s, e))
    dur = len(a) / sr; cuts = []
    for s, e in sil:
        if s < 0.01: cuts.append((0, max(0, e - 0.12))); continue
        if e > dur - 0.01: cuts.append((min(dur, s + 0.6), dur)); continue
        keep = 0.30 if any(s - 0.5 < x < e + 0.3 for x in sentence_end_times) else 0.13
        if e - s > keep: cuts.append((s + keep / 2, e - keep / 2))
    segs, t = [], 0.0
    for c0, c1 in cuts:
        if c0 > t: segs.append((t, c0))
        t = c1
    if t < dur: segs.append((t, dur))
    xf = int(0.006 * sr); parts = []
    for s, e in segs:
        p = a[int(s * sr):int(e * sr)].astype(np.float32)
        if len(p) > 2 * xf:
            p[:xf] *= np.linspace(0, 1, xf); p[-xf:] *= np.linspace(1, 0, xf)
        parts.append(p)
    out = np.concatenate(parts).astype(np.int16)
    with wave.open(f"{work}/tight.wav", "w") as o:
        o.setnchannels(1); o.setsampwidth(2); o.setframerate(sr); o.writeframes(out.tobytes())
    def mp(x):
        acc = 0.0
        for s, e in segs:
            if x < s: return acc
            if x <= e: return acc + (x - s)
            acc += e - s
        return acc
    return len(out) / sr, mp

# ---------------------------------------------------------------- graphics helpers
def sprite_text(s, fn, fill, pad=16, stroke=0, sf=None):
    b = fn.getbbox(s, stroke_width=stroke); w = b[2] - b[0] + 2 * pad; h = b[3] - b[1] + 2 * pad
    im = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    ImageDraw.Draw(im).text((pad - b[0], pad - b[1]), s, font=fn, fill=fill, stroke_width=stroke, stroke_fill=sf)
    return im

def box(w, h, fill=None, outline=None, width=0, r=40):
    im = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    ImageDraw.Draw(im).rounded_rectangle([width // 2, width // 2, w - 1 - width // 2, h - 1 - width // 2],
                                         radius=r, fill=fill, outline=outline, width=width)
    return im

def eo(x): x = max(0, min(1, x)); return 1 - (1 - x) ** 3
def eb(x):
    x = max(0, min(1, x)); c1 = 1.70158; c3 = c1 + 1; return 1 + c3 * (x - 1) ** 3 + c1 * (x - 1) ** 2

def paste(im, spr, cx, cy, sc=1.0, al=1.0):
    if al <= 0.01 or sc <= 0.01: return
    s = spr
    if abs(sc - 1) > 0.005:
        s = spr.resize((max(1, int(spr.width * sc)), max(1, int(spr.height * sc))), Image.BILINEAR)
    if al < 0.999:
        s = s.copy(); s.putalpha(s.getchannel("A").point(lambda v: int(v * al)))
    im.alpha_composite(s, (int(cx - s.width / 2), int(cy - s.height / 2)))

STY = {"kicker": ("Bold", 54, RED), "title": ("Black", 88, DARK), "accent": ("Black", 96, RED),
       "green": ("Black", 90, GREEN), "body": ("Bold", 58, DARK), "handle": (None, 70, RED)}

def make_card(lines, w=920):
    sps = []
    for txt, st in lines:
        wgt, size, col = STY.get(st, STY["body"])
        fn = fpop("Bold", size) if wgt is None else fdev(wgt, size)
        sp = sprite_text(txt, fn, col, pad=6)
        if sp.width > w - 80: sp = sp.resize((w - 80, int(sp.height * (w - 80) / sp.width)), Image.LANCZOS)
        sps.append(sp)
    h = sum(s.height for s in sps) + 100 + 10 * (len(sps) - 1)
    shadow = Image.new("RGBA", (w + 60, h + 60), (0, 0, 0, 0))
    ImageDraw.Draw(shadow).rounded_rectangle([30, 40, w + 30, h + 40], radius=40, fill=(0, 0, 0, 120))
    shadow = shadow.filter(ImageFilter.GaussianBlur(14))
    card = box(w, h, fill=(255, 255, 255, 240), r=40)
    ImageDraw.Draw(card).rounded_rectangle([0, 0, 14, h - 1], radius=7, fill=GOLD + (255,))
    y = 50
    for s in sps:
        card.alpha_composite(s, (w // 2 - s.width // 2, y)); y += s.height + 10
    shadow.alpha_composite(card, (30, 30))
    return shadow

def load_photo(src, cache):
    if src.startswith("http"):
        fn = os.path.join(cache, hashlib.md5(src.encode()).hexdigest() + ".jpg")
        if not os.path.exists(fn):
            u = src.split("?")[0] + "?fm=jpg&q=90&w=4000" if "images.unsplash.com" in src else src
            run(f'curl -sL -A "ReelMaker/1.0" -o "{fn}" "{u}"')
        src = fn
    elif not os.path.isabs(src):
        src = os.path.join(REPO, src)
    return Image.open(src).convert("RGB")

# ---------------------------------------------------------------- main
def main(spec_path):
    spec = json.load(open(spec_path))
    out = spec["out"]; work = out + ".work"; os.makedirs(work, exist_ok=True)
    cache = os.path.join(work, "photos"); os.makedirs(cache, exist_ok=True)
    random.seed(spec.get("music_seed", 1))

    # --- audio
    script = spec["script"]
    TEXT_MODE = not spec.get("voice")
    if not TEXT_MODE:
        a, sr = load_voice(spec["voice"], work)
        wh = transcribe(work)
        swords = script.split()
        times = align(swords, wh)
        send = [times[i][1] for i, w in enumerate(swords) if re.search(r"[।?!.]$", w)]
        TOTAL, mp = tighten(a, sr, work, send)
        times = [[mp(s), mp(e)] for s, e in times]
        TOTAL = round(TOTAL + 0.2, 2)
    else:
        # no recording: optional real intro clip of Rohit, then the script shown as timed text with music
        intro = spec.get("intro_voice"); intro_text = spec.get("intro_text", "")
        t = 0.0; times = []; swords = []
        if intro:
            ip = intro if os.path.isabs(intro) else os.path.join(REPO, intro)
            run(f'ffmpeg -loglevel error -y -i "{ip}" -ac 1 -ar 48000 "{work}/mono.wav"')
            idur = float(subprocess.run(f'ffprobe -v error -show_entries format=duration -of csv=p=0 "{work}/mono.wav"',
                                        shell=True, capture_output=True, text=True).stdout)
            iw = intro_text.split()
            for k, w in enumerate(iw):
                times.append([0.2 + (idur - 0.4) * k / len(iw), 0.2 + (idur - 0.4) * (k + 1) / len(iw)]); swords.append(w)
            t = idur + 0.3
        rate = float(spec.get("seconds_per_word", 0.40))
        for w in script.split():
            d = rate * (1.0 + 0.04 * max(0, len(w) - 5))
            times.append([t, t + d]); swords.append(w); t += d
            if re.search(r"[।?!]$", w): t += 0.45
            elif re.search(r"[,:;]$", w): t += 0.2
        TOTAL = round(t + 0.8, 2)
        script = " ".join(swords)
        sr = 48000
        n = int(TOTAL * sr); a = np.zeros(n, dtype=np.int16)
        if intro:
            w_ = wave.open(f"{work}/mono.wav"); ia = np.frombuffer(w_.readframes(w_.getnframes()), dtype=np.int16)
            a[:min(n, len(ia))] = ia[:n]
        with wave.open(f"{work}/tight.wav", "w") as o:
            o.setnchannels(1); o.setsampwidth(2); o.setframerate(sr); o.writeframes(a.tobytes())

    # --- captions: chunks of <=4 words, break after punctuation
    chunks, cur = [], []
    for i, w in enumerate(swords):
        cur.append(i)
        if len(cur) >= 4 or re.search(r"[।?!,.:;]$", w):
            chunks.append(cur); cur = []
    if cur: chunks.append(cur)

    # --- sections
    def find_at(phrase):
        pw = phrase.split()
        for i in range(len(swords) - len(pw) + 1):
            if [re.sub(r"[।?!,.:;]", "", x) for x in swords[i:i + len(pw)]] == [re.sub(r"[।?!,.:;]", "", x) for x in pw]:
                return i
        raise SystemExit(f"section 'at' phrase not found in script: {phrase}")
    secs = []
    for k, s in enumerate(spec["sections"]):
        t0 = 0.0 if k == 0 else max(0.0, times[find_at(s["at"])][0] - 0.15)
        secs.append([t0, None, s])
    for k in range(len(secs)): secs[k][1] = secs[k + 1][0] if k + 1 < len(secs) else TOTAL
    S = [(x[0], x[1]) for x in secs]

    # --- prepare visuals
    PW, PH = int(W * 1.15), int(H * 1.15)
    pimgs = []
    for _, _, s in secs:
        im = load_photo(s["photo"], cache); r = max(PW / im.width, PH / im.height)
        im = im.resize((int(im.width * r) + 1, int(im.height * r) + 1), Image.LANCZOS)
        x = (im.width - PW) // 2; y = (im.height - PH) // 2
        im = ImageEnhance.Contrast(ImageEnhance.Color(im.crop((x, y, x + PW, y + PH))).enhance(1.15)).enhance(1.05)
        pimgs.append(im)
    cards = [make_card(s["card"]) for _, _, s in secs]
    grad = Image.new("RGBA", (W, H), (0, 0, 0, 0)); gd = ImageDraw.Draw(grad)
    for y in range(H):
        gd.line([(0, y), (W, y)], fill=(8, 12, 30, min(235, int(45 + 185 * (y / H) ** 1.8))))
    vign = Image.new("L", (W, H), 0); ImageDraw.Draw(vign).ellipse([-250, -150, W + 250, H + 150], fill=255)
    vign = vign.filter(ImageFilter.GaussianBlur(160))
    vig = Image.new("RGBA", (W, H), (0, 0, 0, 150)); vig.putalpha(vign.point(lambda v: int((255 - v) * 0.55)))
    grad.alpha_composite(vig)
    leak = Image.new("RGBA", (900, 2600), (0, 0, 0, 0))
    ImageDraw.Draw(leak).rectangle([300, 0, 600, 2600], fill=(255, 210, 120, 110))
    leak = leak.filter(ImageFilter.GaussianBlur(90)).rotate(25, expand=True)
    rng = random.Random(3)
    parts = [(rng.uniform(0, W), rng.uniform(0, H), rng.uniform(2, 5), rng.uniform(20, 60)) for _ in range(18)]
    badge_txt = spec.get("badge", "BREAKING NEWS")
    bfont = fpop("Bold", 50) if re.match(r"^[ -~]+$", badge_txt) else fdev("Black", 54)
    bt = sprite_text(badge_txt, bfont, WHITE, pad=4)
    badge = box(bt.width + 90, 92, fill=RED + (255,), r=14)
    ImageDraw.Draw(badge).ellipse([26, 34, 50, 58], fill=WHITE + (255,))
    badge.alpha_composite(bt, (62 + (badge.width - 62) // 2 - bt.width // 2 - 10, 46 - bt.height // 2))
    lt = None
    if spec.get("lower_third"):
        l1, l2 = (spec["lower_third"] + [""])[:2]
        lt = box(1000, 150 if l2 else 100, fill=(10, 15, 35, 225), r=20)
        ImageDraw.Draw(lt).rectangle([0, 20, 10, lt.height - 20], fill=GOLD + (255,))
        s1 = sprite_text(l1, fdev("Bold", 46), WHITE, pad=4)
        if s1.width > 950: s1 = s1.resize((950, int(s1.height * 950 / s1.width)), Image.LANCZOS)
        lt.alpha_composite(s1, (500 - s1.width // 2, 44 - s1.height // 2))
        if l2:
            s2 = sprite_text(l2, fdev("SemiBold", 34), GOLD, pad=4)
            if s2.width > 950: s2 = s2.resize((950, int(s2.height * 950 / s2.width)), Image.LANCZOS)
            lt.alpha_composite(s2, (500 - s2.width // 2, 108 - s2.height // 2))
    handle = sprite_text("@rohit_tec_legal", fpop("Medium", 40), MUTED)
    credit = sprite_text("Photos: Unsplash / Wikimedia Commons", fpop("Medium", 24), (205, 205, 215), pad=4)
    capf = fdev("Black", 76)
    wsp_w = {}; wsp_y = {}
    def wsprite(i, hi):
        key = (i, hi)
        if key not in wsp_w:
            wsp_w[key] = sprite_text(swords[i], capf, YEL if hi else WHITE, pad=6, stroke=7, sf=(0, 0, 0))
        return wsp_w[key]

    def frame(t):
        k = max(i for i, (a0, _) in enumerate(S) if t >= a0 - 1e-6) if t >= 0 else 0
        a0, a1 = S[k]; u = (t - a0) / max(0.01, a1 - a0); tr = t - a0
        # Ken Burns + punch-in on section start
        z = (1.0 + 0.10 * u) if k % 2 == 0 else (1.10 - 0.10 * u)
        if k > 0 and tr < 0.35: z *= 1 + 0.08 * (1 - eo(tr / 0.35))
        cw, ch = int(W * 1.15 / z), int(H * 1.15 / z)
        sway = (PW - cw) / 2
        dx = int(sway + sway * 0.6 * math.sin(u * math.pi - math.pi / 2) * (1 if k % 3 else -1)); dy = (PH - ch) // 2
        im = pimgs[k].crop((dx, dy, dx + cw, dy + ch)).resize((W, H), Image.BICUBIC, reducing_gap=2.0).convert("RGBA")
        im.alpha_composite(grad)
        d = ImageDraw.Draw(im)
        for (x, y, r, sp) in parts:
            yy = (y - t * sp) % H; d.ellipse([x - r, yy - r, x + r, yy + r], fill=(240, 190, 70, 60))
        # light leak sweep on transitions
        if k > 0 and tr < 0.7:
            lx = int(-leak.width + (W + leak.width) * (tr / 0.7)); im.alpha_composite(leak, (lx, -300))
        # progress bar
        d.rectangle([0, 0, W, 14], fill=(255, 255, 255, 40)); d.rectangle([0, 0, int(W * t / TOTAL), 14], fill=GOLD + (255,))
        # badge (pulsing)
        paste(im, badge, W / 2, 150, 1 + 0.03 * math.sin(t * 6), eo(t / 0.3))
        # card
        x = (tr / 0.45) if k > 0 else (t / 0.6); out_a = min(1, (a1 - t) / 0.25) if k < len(S) - 1 else 1
        mode = k % 3
        if k == 0:
            paste(im, cards[k], W / 2, 760, 0.6 + 0.4 * eb(x), min(1, eo(x * 2)))
        elif mode == 1:
            paste(im, cards[k], W / 2 + 760 * (1 - eo(x)), 760, 1, min(eo(x * 2), out_a))
        elif mode == 2:
            paste(im, cards[k], W / 2 - 760 * (1 - eo(x)), 760, 1, min(eo(x * 2), out_a))
        else:
            paste(im, cards[k], W / 2, 760 + 200 * (1 - eo(x)), eb(x), min(eo(x * 2), out_a))
        # lower third
        if lt is not None and 1.0 < t < S[-1][0]:
            paste(im, lt, W / 2 - 1100 * (1 - eo((t - 1.0) / 0.5)), 1655, 1, 1)
        # karaoke caption
        for ch_ in chunks:
            c0 = times[ch_[0]][0]; c1 = times[ch_[-1]][1]
            nxt = None
            if c0 - 0.05 <= t < c1 + 0.08:
                sprs = []
                for i in ch_:
                    hi = times[i][0] - 0.03 <= t < times[i][1] + 0.03 or (t >= times[i][1] and i == ch_[-1])
                    sprs.append(wsprite(i, hi))
                gap = 2; tw = sum(s.width for s in sprs) + gap * (len(sprs) - 1)
                sc = min(1.0, 1020 / tw)
                pop = 0.85 + 0.15 * eb((t - c0 + 0.05) / 0.16)
                line = Image.new("RGBA", (tw, max(s.height for s in sprs)), (0, 0, 0, 0)); xx = 0
                for s in sprs: line.alpha_composite(s, (xx, line.height - s.height)); xx += s.width + gap
                paste(im, line, W / 2, 1430, sc * pop, min(1, (t - c0 + 0.05) / 0.08))
                break
        im.alpha_composite(handle, (W // 2 - handle.width // 2, 1790 - handle.height // 2))
        im.alpha_composite(credit, (W - credit.width - 18, 1880 - credit.height // 2))
        if k > 0 and tr < 0.16:
            im.alpha_composite(Image.new("RGBA", (W, H), (255, 255, 255, int(150 * (1 - tr / 0.16)))))
        fo = min(1, (TOTAL - t) / 0.4)
        if fo < 1: im.alpha_composite(Image.new("RGBA", (W, H), (0, 0, 0, int(255 * (1 - fo)))))
        return im.convert("RGB")

    if os.environ.get("STILLS"):
        for t in [float(x) for x in os.environ["STILLS"].split(",")]:
            frame(t).resize((360, 640)).save(f"{work}/still_{t}.png")
        print("stills in", work); return

    # --- video
    nf = int(TOTAL * FPS); tmp = f"{work}/tmp_video.mp4"
    pr = subprocess.Popen(["ffmpeg", "-loglevel", "error", "-y", "-f", "rawvideo", "-pix_fmt", "rgb24", "-s", f"{W}x{H}",
                           "-r", str(FPS), "-i", "-", "-vf",
                           "scale=1124:1998:flags=lanczos,crop=1080:1920:x='22+9*sin(t*1.3)+5*sin(t*2.9)':y='39+11*sin(t*1.1)+5*sin(t*3.7)',unsharp=5:5:0.4",
                           "-c:v", "libx264", "-crf", "16", "-preset", "medium", "-profile:v", "high", "-maxrate", "14M", "-bufsize", "20M", "-pix_fmt", "yuv420p", tmp], stdin=subprocess.PIPE)
    for n in range(nf): pr.stdin.write(frame(n / FPS).tobytes())
    pr.stdin.close(); assert pr.wait() == 0
    os.replace(tmp, f"{work}/video.mp4")

    # --- audio mix
    if TEXT_MODE:
        run(f'ffmpeg -loglevel error -y -i "{work}/tight.wav" -af "highpass=f=80,afftdn=nf=-25,volume=2.2,alimiter=limit=0.9" -ar 44100 -ac 2 "{work}/voice.wav"')
    else:
        run(f'ffmpeg -loglevel error -y -i "{work}/tight.wav" -af "highpass=f=80,afftdn=nf=-25,'
            f'acompressor=threshold=-20dB:ratio=3:attack=5:release=100,loudnorm=I=-15:TP=-1.5:LRA=9" -ar 44100 -ac 2 "{work}/voice.wav"')
    hits = ",".join(f"{a0:.2f}" for a0, _ in S)
    run(f'python3 "{HERE}/music.py" "{work}/music.wav" {TOTAL} {hits} {spec.get("music_seed", 1)}')
    run(f'ffmpeg -loglevel error -y -i "{work}/voice.wav" -i "{work}/music.wav" -filter_complex '
        f'"[0]asplit=2[v][sc];[1]volume={0.95 if TEXT_MODE else 0.55}[m];[m][sc]sidechaincompress=threshold=0.03:ratio=6:attack=20:release=350[md];'
        f'[v][md]amix=inputs=2:duration=longest:normalize=0,alimiter=limit=0.95[a]" -map "[a]" "{work}/mix.wav"')
    run(f'ffmpeg -loglevel error -y -i "{work}/video.mp4" -i "{work}/mix.wav" -map 0:v -map 1:a -c:v copy -c:a aac -b:a 160k '
        f'-shortest -movflags +faststart "{work}/final_tmp.mp4"')
    os.replace(f"{work}/final_tmp.mp4", out)
    fit_size(out, work, TOTAL)
    print("OK", out, TOTAL, os.path.getsize(out) // 1024, "KB")

def fit_size(out, work, dur, limit_mb=18.5):
    """jsDelivr serves GitHub files only up to 20 MB -> two-pass re-encode to fit"""
    if os.path.getsize(out) <= limit_mb * 1024 * 1024: return
    vk = int(limit_mb * 8192 / dur - 170)
    run(f'cd "{work}" && ffmpeg -loglevel error -y -i "{out}" -c:v libx264 -preset slow -b:v {vk}k -pass 1 -an -f null /dev/null && '
        f'ffmpeg -loglevel error -y -i "{out}" -c:v libx264 -preset slow -b:v {vk}k -pass 2 -c:a copy -movflags +faststart "{work}/fit.mp4"')
    os.replace(f"{work}/fit.mp4", out)

if __name__ == "__main__":
    if sys.argv[1] == "--fit":
        p_ = sys.argv[2]; d_ = float(subprocess.run(f'ffprobe -v error -show_entries format=duration -of csv=p=0 "{p_}"', shell=True, capture_output=True, text=True).stdout)
        os.makedirs(p_ + ".fitwork", exist_ok=True); fit_size(p_, p_ + ".fitwork", d_); print(os.path.getsize(p_) // 1024, "KB")
    else:
        main(sys.argv[1])
