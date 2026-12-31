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
    segs, _ = m.transcribe(a, language="hi", word_timestamps=True, beam_size=5, condition_on_previous_text=False)
    words = []
    for s in segs:
        for w in s.words:
            words.append((w.start, w.end, w.word.strip()))
    return words

def align(script_words, wh):
    """map each script word -> (start,end) using char-level matching against whisper words"""
    # whisper writes numbers as digits ("5000") while the script spells them out ("पाँच हज़ार"):
    # drop digits on the whisper side and number words on the script side (they get interpolated),
    # and ignore nukta / chandrabindu spelling differences, so later words stay aligned.
    NUMW = set("एक दो तीन चार पाँच पांच छह छः सात आठ नौ दस ग्यारह बारह तेरह चौदह पंद्रह सोलह सत्रह अठारह उन्नीस बीस तीस चालीस पचास साठ सत्तर अस्सी नब्बे सौ हज़ार हजार लाख करोड़ करोड इकतीस".split())
    def norm(s):
        s = re.sub(r"[^ऀ-ॿa-zA-Z]", "", s)
        return s.replace("\u093c", "").replace("\u0901", "\u0902")
    sc, sc_idx = "", []
    for i, w in enumerate(script_words):
        if re.sub(r"[^ऀ-ॿ]", "", w) in NUMW: continue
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

def tighten(a, sr, work, sentence_end_times, gentle=False):
    """shorten pauses/hesitations; returns new audio and time-mapping fn"""
    log = subprocess.run(f'ffmpeg -i "{work}/mono.wav" -af silencedetect=n=-38dB:d={0.45 if gentle else 0.22} -f null -',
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
        if gentle: keep = 0.34                      # narrator: only shorten long gaps, never chop inside sentences
        else: keep = 0.30 if any(s - 0.5 < x < e + 0.3 for x in sentence_end_times) else 0.13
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

STY = {"kicker": ("Bold", 50, WHITE), "title": ("Black", 104, WHITE), "accent": ("Black", 112, YEL),
       "green": ("Black", 104, (120, 235, 140)), "body": ("Bold", 62, WHITE), "handle": (None, 76, YEL)}

def make_card(lines, w=1000):
    """v3 card: red kicker pill on top + big white/yellow text on a dark glass panel with gold rim"""
    kick = [t for t, st in lines if st == "kicker"]
    rest = [(t, st) for t, st in lines if st != "kicker"]
    sps = []
    for txt, st in rest:
        wgt, size, col = STY.get(st, STY["body"])
        fn = fpop("Bold", size) if wgt is None else fdev(wgt, size)
        sp = sprite_text(txt, fn, col, pad=6, stroke=3, sf=(0, 0, 0))
        if sp.width > w - 90: sp = sp.resize((w - 90, int(sp.height * (w - 90) / sp.width)), Image.LANCZOS)
        sps.append(sp)
    h = sum(s.height for s in sps) + 110 + 6 * max(0, len(sps) - 1)
    top = 50 if kick else 0
    out = Image.new("RGBA", (w + 60, h + top + 70), (0, 0, 0, 0))
    sh = Image.new("RGBA", out.size, (0, 0, 0, 0))
    ImageDraw.Draw(sh).rounded_rectangle([30, top + 44, w + 30, top + h + 44], radius=44, fill=(0, 0, 0, 150))
    out.alpha_composite(sh.filter(ImageFilter.GaussianBlur(16)))
    panel = Image.new("RGBA", (w, h), (0, 0, 0, 0)); pd = ImageDraw.Draw(panel)
    for y in range(h):     # navy -> deep purple gradient
        f = y / max(1, h - 1)
        pd.line([(0, y), (w, y)], fill=(int(14 + 30 * f), int(20 + 4 * f), int(52 + 40 * f), 228))
    mask = Image.new("L", (w, h), 0); ImageDraw.Draw(mask).rounded_rectangle([0, 0, w - 1, h - 1], radius=44, fill=255)
    panel.putalpha(Image.fromarray(np.minimum(np.array(panel.split()[3]), np.array(mask))))
    ImageDraw.Draw(panel).rounded_rectangle([2, 2, w - 3, h - 3], radius=42, outline=GOLD + (255,), width=5)
    y = 62 if kick else 52
    for sp in sps:
        panel.alpha_composite(sp, (w // 2 - sp.width // 2, y)); y += sp.height + 6
    out.alpha_composite(panel, (30, top + 30))
    if kick:
        kt = sprite_text(kick[0], fdev("Bold", 50), WHITE, pad=4)
        kb = box(min(w - 40, kt.width + 70), kt.height + 26, fill=RED + (255,), r=30)
        if kt.width > kb.width - 40: kt = kt.resize((kb.width - 40, int(kt.height * (kb.width - 40) / kt.width)), Image.LANCZOS)
        kb.alpha_composite(kt, (kb.width // 2 - kt.width // 2, kb.height // 2 - kt.height // 2))
        out.alpha_composite(kb, (30 + w // 2 - kb.width // 2, 0))
    return out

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


# ---------------------------------------------------------------- narrator voice (fallback, NOT Rohit's voice)
KOKORO_DIR = "/tmp/kokoro"
LETTERS = {"A": "ए", "B": "बी", "C": "सी", "D": "डी", "E": "ई", "F": "एफ़", "G": "जी", "H": "एच", "I": "आई", "J": "जे",
           "K": "के", "L": "एल", "M": "एम", "N": "एन", "O": "ओ", "P": "पी", "Q": "क्यू", "R": "आर", "S": "एस", "T": "टी",
           "U": "यू", "V": "वी", "W": "डब्ल्यू", "X": "एक्स", "Y": "वाई", "Z": "ज़ेड"}
WORDS = {"Follow": "फॉलो", "follow": "फॉलो", "Save": "सेव", "Share": "शेयर", "Act": "एक्ट", "Court": "कोर्ट",
         "Supreme": "सुप्रीम", "High": "हाई", "online": "ऑनलाइन", "e": "ई"}

def tts_text(s):
    s = re.sub(r"(\d+)\((\d+)\)", r"\1, उपधारा \2", s)                 # 173(4) -> 173, उपधारा 4
    s = re.sub(r"(\d+)([A-Z])\b", lambda m: m.group(1) + " " + LETTERS[m.group(2)], s)   # 498A -> 498 ए
    s = s.replace("-", " ")
    def word(m):
        w = m.group(0)
        if w in WORDS: return WORDS[w]
        if w.isupper() or len(w) <= 3: return " ".join(LETTERS.get(c.upper(), c) for c in w)
        return w
    return re.sub(r"[A-Za-z]+", word, s)

PIPER_DIR = os.path.expanduser("~/.cache/piper")
def narrate(script, voice, work, speed=1.06):
    """voice: 'piper:hi_IN-rohan-medium' (default, smooth native Hindi) or a Kokoro voice id like 'hm_psi'"""
    import soundfile as sf
    sents = [x.strip() for x in re.findall(r"[^।?!]+[।?!]?", script) if x.strip()]
    parts = []
    if voice.startswith("st:"):   # Supertonic 3 (44.1 kHz, natural Hindi; styles M1-M5, F1-F5), e.g. "tts:st:M5"
        from supertonic import TTS
        tts = TTS(model="supertonic-3", auto_download=True); sr = tts.sample_rate
        style = tts.get_voice_style(voice_name=voice[3:])
        for s in sents:
            w, _ = tts.synthesize(tts_text(s), voice_style=style, lang="hi", total_steps=16, speed=speed)
            w = np.squeeze(w).astype(np.float32); on = np.where(np.abs(w) > 0.01)[0]
            if len(on): w = w[max(0, on[0] - int(sr * .04)): on[-1] + int(sr * .10)]
            parts.append(w); parts.append(np.zeros(int(sr * (0.30 if s.endswith("?") else 0.22))))
    elif voice.startswith("piper:"):
        from piper import PiperVoice, SynthesisConfig
        pv = PiperVoice.load(f"{PIPER_DIR}/{voice[6:]}.onnx"); sr = pv.config.sample_rate
        cfg = SynthesisConfig(length_scale=1.0 / speed, noise_scale=0.55, noise_w_scale=0.6)
        for s in sents:
            a = np.concatenate([c.audio_float_array for c in pv.synthesize(tts_text(s), syn_config=cfg)])
            parts.append(a); parts.append(np.zeros(int(sr * (0.32 if s.endswith("?") else 0.24))))
    else:
        os.makedirs(KOKORO_DIR, exist_ok=True)
        mo, vo = f"{KOKORO_DIR}/kokoro-v1.0.onnx", f"{KOKORO_DIR}/voices-v1.0.bin"
        base = "https://github.com/thewh1teagle/kokoro-onnx/releases/download/model-files-v1.0/"
        if not os.path.exists(mo): run(f'curl -sL -o "{mo}" {base}kokoro-v1.0.onnx')
        if not os.path.exists(vo): run(f'curl -sL -o "{vo}" {base}voices-v1.0.bin')
        from kokoro_onnx import Kokoro
        k = Kokoro(mo, vo)
        for s in sents:
            a, sr = k.create(tts_text(s), voice=voice, speed=speed, lang="hi")
            parts.append(a); parts.append(np.zeros(int(sr * (0.32 if s.endswith("?") else 0.24))))
    a = np.concatenate(parts).astype(np.float32)
    a = a / (np.abs(a).max() + 1e-6) * 0.9
    sf.write(f"{work}/narration.wav", a, sr)
    return f"{work}/narration.wav"

EMOJI_FONT = "/usr/share/fonts/truetype/noto/NotoColorEmoji.ttf"
def emoji_sprite(ch, size):
    try:
        f = ImageFont.truetype(EMOJI_FONT, 109)
        im = Image.new("RGBA", (150, 150), (0, 0, 0, 0))
        ImageDraw.Draw(im).text((10, 10), ch, font=f, embedded_color=True)
        bb = im.getbbox()
        if not bb: return None
        im = im.crop(bb)
        return im.resize((size, int(im.height * size / im.width)), Image.LANCZOS)
    except Exception:
        return None

def file_bubble(greet, fname, size_txt="6.2 MB"):
    """generic chat message with a file attached (scam-alert reels). Returns (sprite, centre offset of the '.apk' part)"""
    im = Image.new("RGBA", (940, 400), (0, 0, 0, 0)); d = ImageDraw.Draw(im)
    d.rounded_rectangle([14, 18, 934, 394], radius=40, fill=(0, 0, 0, 120))
    d.rounded_rectangle([4, 4, 924, 380], radius=40, fill=(252, 252, 250, 255))
    d.text((40, 24), "+91 98XXX XXXXX", font=fpop("Bold", 36), fill=(210, 60, 50))
    im.alpha_composite(sprite_text(greet, fdev("Black", 62), DARK, pad=4), (36, 78))
    d.rounded_rectangle([30, 190, 898, 350], radius=26, fill=(226, 238, 230, 255))
    d.rounded_rectangle([52, 210, 160, 330], radius=16, fill=(40, 150, 90, 255))
    d.text((106, 270), "APK", font=fpop("Bold", 40), fill=WHITE, anchor="mm")
    base, ext = os.path.splitext(fname); f = fpop("Bold", 46)
    d.text((184, 214), base, font=f, fill=DARK); x = 184 + d.textlength(base, font=f)
    d.text((x, 214), ext, font=f, fill=(215, 40, 35)); xe = x + d.textlength(ext, font=f)
    d.text((184, 284), size_txt + "  •  APK", font=fpop("Medium", 32), fill=(95, 100, 115))
    return im, ((x + xe) / 2 - 470, 244 - 200)

def fireworks(im, t, seed=5):
    rg = random.Random(seed); ov = Image.new("RGBA", (W, H), (0, 0, 0, 0)); d = ImageDraw.Draw(ov)
    cols = [(255, 215, 90), (255, 110, 90), (120, 220, 255), (190, 255, 150), (255, 150, 230)]
    for b in range(24):
        t0 = b * 0.42 + rg.uniform(0, .2) - 0.3; cx = rg.uniform(90, W - 90); cy = rg.uniform(230, 560); col = rg.choice(cols); R = rg.uniform(190, 330)
        u = (t - t0) / 1.3
        ang = [(rg.uniform(0, 6.283), rg.uniform(.55, 1)) for _ in range(46)]
        if not 0 <= u < 1: continue
        for a, m in ang:
            for q in range(4):
                v = u - q * 0.035
                if v <= 0: continue
                r = R * m * eo(v); x = cx + r * math.cos(a); y = cy + r * math.sin(a) + 130 * v * v; z = max(1, 5.5 * (1 - u) - q * .8 + 1)
                d.ellipse([x - z, y - z, x + z, y + z], fill=col + (int(235 * (1 - u) * (1 - q * .22)),))
    im.alpha_composite(ov)

def rotate(spr, deg): return spr.rotate(deg, resample=Image.BICUBIC, expand=True)

# ---------------------------------------------------------------- main
def main(spec_path):
    spec = json.load(open(spec_path))
    out = spec["out"]; work = out + ".work"; os.makedirs(work, exist_ok=True)
    cache = os.path.join(work, "photos"); os.makedirs(cache, exist_ok=True)
    seed = int(spec.get("music_seed", 1)); random.seed(seed)
    script = spec["script"]
    voice = spec.get("voice")
    AI_VOICE = isinstance(voice, str) and voice.startswith("tts:")
    TEXT_MODE = not voice

    # ------------------------------------------------ audio + word timings
    if not TEXT_MODE:
        src = narrate(script, voice[4:], work, float(spec.get("tts_speed", 1.0 if voice.startswith("tts:piper") else 1.06))) if AI_VOICE else voice
        a, sr = load_voice(src, work)
        wh = transcribe(work)
        swords = script.split()
        times = align(swords, wh)
        send = [times[i][1] for i, w in enumerate(swords) if re.search(r"[।?!.]$", w)]
        TOTAL, mp = tighten(a, sr, work, send, gentle=AI_VOICE)
        times = [[mp(s), mp(e)] for s, e in times]
        TOTAL = round(TOTAL + 0.6, 2)
    else:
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
        sr = 48000; n = int(TOTAL * sr); a = np.zeros(n, dtype=np.int16)
        if intro:
            w_ = wave.open(f"{work}/mono.wav"); ia = np.frombuffer(w_.readframes(w_.getnframes()), dtype=np.int16)
            a[:min(n, len(ia))] = ia[:n]
        with wave.open(f"{work}/tight.wav", "w") as o:
            o.setnchannels(1); o.setsampwidth(2); o.setframerate(sr); o.writeframes(a.tobytes())

    def clean(w): return re.sub(r"[।?!,.:;]", "", w)
    def find_at(phrase, start=0):
        pw = [clean(x) for x in phrase.split()]
        for i in range(start, len(swords) - len(pw) + 1):
            if [clean(x) for x in swords[i:i + len(pw)]] == pw: return i
        raise SystemExit(f"'at' phrase not found in script: {phrase}")

    # ------------------------------------------------ hook = first sentence (or spec["hook"]["until"])
    hk = spec.get("hook") or {}
    if "until" in hk: hook_last = find_at(hk["until"]) + len(hk["until"].split()) - 1
    else:
        hook_last = next((i for i, w in enumerate(swords) if re.search(r"[।?!]$", w)), min(5, len(swords) - 1))
        if TEXT_MODE and spec.get("intro_voice"):   # skip the intro words, hook is the first real sentence
            ni = len(spec.get("intro_text", "").split())
            hook_last = next((i for i, w in enumerate(swords) if i >= ni and re.search(r"[।?!]$", w)), hook_last)
    HOOK_END = max(2.2, times[hook_last][1] + 0.15)
    hook_lines = hk.get("lines")
    if not hook_lines:
        hw = [clean(w) for w in swords[(len(spec.get("intro_text", "").split()) if TEXT_MODE and spec.get("intro_voice") else 0):hook_last + 1]]
        half = (len(hw) + 1) // 2
        hook_lines = [[" ".join(hw[:half]), "white"], [" ".join(hw[half:]) + ("?" if swords[hook_last].endswith("?") else ""), "yellow"]]

    # ------------------------------------------------ captions (<=3 words) & stickers (numbers / sections)
    chunks, cur = [], []
    for i, w in enumerate(swords):
        if i <= hook_last: continue
        cur.append(i)
        if len(cur) >= 3 or re.search(r"[।?!,.:;]$", w): chunks.append(cur); cur = []
    if cur: chunks.append(cur)
    stickers = []
    for i, w in enumerate(swords):
        if i <= hook_last or not re.search(r"\d", w): continue
        txt = clean(w)
        if i > 0 and clean(swords[i - 1]) in ("धारा", "पहले", "अब", "उपधारा", "सेक्शन", "Section", "अनुच्छेद", "आर्टिकल"):
            txt = clean(swords[i - 1]) + " " + txt
        if i + 1 < len(swords) and clean(swords[i + 1]) in ("दिन", "साल", "महीने", "महीना", "घंटे", "लाख", "करोड़", "रुपये", "गुना", "वर्ष"):
            txt = txt + " " + clean(swords[i + 1])
        t0 = times[i][0]
        if stickers and t0 - stickers[-1][0] < 0.9: continue
        stickers.append([t0, t0 + 1.6, txt])
    for k in range(len(stickers) - 1): stickers[k][1] = min(stickers[k][1], stickers[k + 1][0] - 0.05)

    # ------------------------------------------------ sections
    secs = []
    for k, s in enumerate(spec["sections"]):
        t0 = 0.0 if k == 0 else max(HOOK_END, times[find_at(s["at"])][0] - 0.15)
        secs.append([t0, None, s])
    for k in range(len(secs)): secs[k][1] = secs[k + 1][0] if k + 1 < len(secs) else TOTAL
    S = [(x[0], x[1]) for x in secs]

    # ------------------------------------------------ visuals
    PW, PH = int(W * 1.18), int(H * 1.18)
    pimgs = []
    for _, _, s in secs:
        im = load_photo(s["photo"], cache); r = max(PW / im.width, PH / im.height)
        if r > 1.0: print(f"WARNING low-res photo ({im.width}x{im.height}), will look blurred, use a bigger one: {s['photo']}")
        im = im.resize((int(im.width * r) + 1, int(im.height * r) + 1), Image.LANCZOS)
        x = (im.width - PW) // 2; y = (im.height - PH) // 2
        im = ImageEnhance.Contrast(ImageEnhance.Color(im.crop((x, y, x + PW, y + PH))).enhance(1.18)).enhance(1.06)
        im = ImageEnhance.Brightness(im).enhance(1.06).filter(ImageFilter.UnsharpMask(radius=2.2, percent=70, threshold=2))
        pimgs.append(im)
    cards = []
    for _, _, s in secs:
        c = make_card(s["card"])
        if s.get("emoji"):
            e = emoji_sprite(s["emoji"], 120)
            if e is not None:
                e = rotate(e, -12); big = Image.new("RGBA", (c.width + 60, c.height + 60), (0, 0, 0, 0))
                big.alpha_composite(c, (30, 50)); big.alpha_composite(e, (big.width - e.width - 4, 0)); c = big
        cards.append(c)
    grad = Image.new("RGBA", (W, H), (0, 0, 0, 0)); gd = ImageDraw.Draw(grad)
    for y in range(H):
        gd.line([(0, y), (W, y)], fill=(8, 12, 30, min(215, int(12 + 185 * (y / H) ** 2.2))))
    vign = Image.new("L", (W, H), 0); ImageDraw.Draw(vign).ellipse([-250, -150, W + 250, H + 150], fill=255)
    vign = vign.filter(ImageFilter.GaussianBlur(160))
    vig = Image.new("RGBA", (W, H), (0, 0, 0, 150)); vig.putalpha(vign.point(lambda v: int((255 - v) * 0.38)))
    grad.alpha_composite(vig)
    hookdark = Image.new("RGBA", (W, H), (5, 8, 20, 85))
    leak = Image.new("RGBA", (900, 2600), (0, 0, 0, 0))
    ImageDraw.Draw(leak).rectangle([300, 0, 600, 2600], fill=(255, 210, 120, 110))
    leak = leak.filter(ImageFilter.GaussianBlur(90)).rotate(25, expand=True)
    rng = random.Random(3)
    parts = [(rng.uniform(0, W), rng.uniform(0, H), rng.uniform(2, 5), rng.uniform(20, 60)) for _ in range(18)]

    badge_txt = spec.get("badge", "BREAKING NEWS")
    bfont = fpop("Bold", 50) if re.match(r"^[ -~]+$", badge_txt) else fdev("Black", 54)
    bt = sprite_text(badge_txt, bfont, WHITE, pad=4)
    be = emoji_sprite(spec.get("badge_emoji", "🚨" if "NEWS" in badge_txt.upper() else "⚖️"), 58)
    bw = bt.width + 70 + (70 if be is not None else 0)
    badge = box(bw, 92, fill=RED + (255,), r=14)
    x0 = 30
    if be is not None: badge.alpha_composite(be, (x0, 46 - be.height // 2)); x0 += be.width + 14
    badge.alpha_composite(bt, (x0, 46 - bt.height // 2))

    # hook text sprites
    HCOL = {"white": WHITE, "yellow": YEL, "red": (255, 90, 80), "gold": GOLD}
    hspr = []
    for txt, col in hook_lines:
        sp = sprite_text(txt, fdev("Black", 128), HCOL.get(col, WHITE), pad=10, stroke=10, sf=(0, 0, 0))
        if sp.width > 1000: sp = sp.resize((1000, int(sp.height * 1000 / sp.width)), Image.LANCZOS)
        hspr.append(sp)
    he = emoji_sprite(hk.get("emoji", "🚨" if "NEWS" in badge_txt.upper() else "⚖️"), 150)
    watch = box(560, 76, fill=(255, 255, 255, 235), r=38)
    wt = sprite_text("आख़िर तक ज़रूर देखें", fdev("Bold", 44), DARK, pad=4); watch.alpha_composite(wt, (280 - wt.width // 2, 38 - wt.height // 2))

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
    credit_txt = spec.get("photo_credit", "Photos: Unsplash / Wikimedia Commons") + (" • AI voice" if AI_VOICE else "")
    credit = sprite_text(credit_txt, fpop("Medium", 24), (205, 205, 215), pad=4)
    capf = fdev("Black", 92)
    wcache = {}
    def wsprite(i, state):
        key = (i, state)
        if key not in wcache:
            if state == "now":
                t_ = sprite_text(swords[i], capf, DARK, pad=6)
                b_ = box(t_.width + 34, t_.height + 14, fill=YEL + (255,), r=22); b_.alpha_composite(t_, (17, 7))
                wcache[key] = rotate(b_, -2)
            else:
                col = GOLD if re.search(r"\d", swords[i]) else WHITE
                wcache[key] = sprite_text(swords[i], capf, col, pad=6, stroke=8, sf=(0, 0, 0))
        return wcache[key]
    scache = {}
    def sticker(txt):
        if txt not in scache:
            t_ = sprite_text(txt, fdev("Black", 70), DARK, pad=6)
            b_ = box(t_.width + 60, t_.height + 34, fill=GOLD + (255,), r=24)
            ImageDraw.Draw(b_).rounded_rectangle([3, 3, b_.width - 4, b_.height - 4], radius=22, outline=WHITE + (255,), width=5)
            b_.alpha_composite(t_, (30, 17)); scache[txt] = rotate(b_, 6)
        return scache[txt]
    # CTA follow button
    fb = box(520, 120, fill=(230, 60, 80, 255), r=60)
    ft = sprite_text("+ Follow", fpop("Bold", 58), WHITE, pad=4); fb.alpha_composite(ft, (260 - ft.width // 2, 60 - ft.height // 2))
    fb2 = box(520, 120, fill=(60, 64, 80, 255), r=60)
    ft2 = sprite_text("Following", fpop("Bold", 58), WHITE, pad=4); fb2.alpha_composite(ft2, (260 - ft2.width // 2, 60 - ft2.height // 2))
    bell = emoji_sprite("🔔", 90)
    bub = file_bubble(*spec["bubble"]) if spec.get("bubble") else None
    stamp = None
    if bub:
        st_ = sprite_text(spec.get("bubble_stamp", "खतरा!"), fdev("Black", 96), WHITE, pad=6)
        stamp = box(st_.width + 60, st_.height + 24, fill=(215, 30, 30, 245), outline=WHITE + (255,), width=7, r=20); stamp.alpha_composite(st_, (30, 12)); stamp = rotate(stamp, 9)
    CTA0 = S[-1][0]; CLICK = CTA0 + 1.6

    def shake_at(t):
        dx = dy = 0.0
        for s0 in [0.0] + [a0 for a0, _ in S[1:]]:
            u = t - s0
            if 0 <= u < 0.5:
                amp = 16 * math.exp(-u * 9); dx += amp * math.sin(u * 70); dy += amp * math.cos(u * 55)
        for s0, _, _ in stickers:
            u = t - s0
            if 0 <= u < 0.25: amp = 6 * math.exp(-u * 14); dx += amp * math.sin(u * 90)
        return dx, dy

    def bgframe(k, t, dx, dy):
        a0, a1 = S[k]; u = (t - a0) / max(0.01, a1 - a0)
        z = (1.0 + 0.12 * u) if k % 2 == 0 else (1.12 - 0.12 * u)
        if t < HOOK_END: z = 1.0 + 0.18 * (1 - eo(t / 0.6)) + 0.05 * (t / HOOK_END)
        z = min(1.25, max(0.95, z))  # guard: very short sections made z tiny/negative (crash 30 Dec 2026)
        cw, ch = int(W * 1.18 / z), int(H * 1.18 / z)
        sway = (PW - cw) / 2
        x = sway + sway * 0.6 * math.sin(u * math.pi - math.pi / 2) * (1 if k % 3 else -1) + dx
        y = (PH - ch) / 2 + dy
        x = int(max(0, min(PW - cw, x))); y = int(max(0, min(PH - ch, y)))
        return pimgs[k].crop((x, y, x + cw, y + ch)).resize((W, H), Image.BICUBIC, reducing_gap=2.0).convert("RGBA")

    def frame(t):
        k = max(i for i, (a0, _) in enumerate(S) if t >= a0 - 1e-6)
        a0, a1 = S[k]; tr = t - a0
        dx, dy = shake_at(t)
        im = bgframe(k, t, dx, dy)
        # transitions between photos (3 styles)
        TD = 0.32
        if k > 0 and tr < TD:
            p = eo(tr / TD); style = k % 3
            old = bgframe(k - 1, t, dx, dy)
            if style == 1:      # whip pan
                blur = int(28 * (1 - p)) + 1
                o2 = old.resize((W // 3, H // 3)).filter(ImageFilter.BoxBlur(blur // 3 + 1)).resize((W, H))
                n2 = im.resize((W // 3, H // 3)).filter(ImageFilter.BoxBlur(blur // 3 + 1)).resize((W, H))
                cv = Image.new("RGBA", (W, H)); off = int(W * p)
                cv.alpha_composite(o2, (-off, 0)) if off < W else None
                cv.alpha_composite(n2, (W - off, 0)) if off > 0 else None
                im = cv
            elif style == 2:    # zoom through
                zz = 1 + 0.35 * (1 - p)
                n2 = im.resize((int(W * zz), int(H * zz)), Image.BILINEAR)
                n2 = n2.crop(((n2.width - W) // 2, (n2.height - H) // 2, (n2.width - W) // 2 + W, (n2.height - H) // 2 + H))
                im = Image.blend(old, n2, p)
        im.alpha_composite(grad)
        if t < HOOK_END + 0.3: im.alpha_composite(hookdark if t < HOOK_END else Image.blend(hookdark, Image.new("RGBA", (W, H), (0, 0, 0, 0)), (t - HOOK_END) / 0.3))
        d = ImageDraw.Draw(im)
        for (x, y, r, sp) in parts:
            yy = (y - t * sp) % H; d.ellipse([x - r, yy - r, x + r, yy + r], fill=(240, 190, 70, 60))
        if k > 0 and tr < 0.7 and k % 3 == 0:
            lx = int(-leak.width + (W + leak.width) * (tr / 0.7)); im.alpha_composite(leak, (lx, -300))
        if spec.get("fireworks") and (t < HOOK_END or k == len(S) - 1): fireworks(im, t if t < HOOK_END else tr)
        d = ImageDraw.Draw(im)
        d.rectangle([0, 0, W, 14], fill=(255, 255, 255, 40)); d.rectangle([0, 0, int(W * t / TOTAL), 14], fill=GOLD + (255,))
        paste(im, badge, W / 2 + dx, 150 + dy, 1 + 0.03 * math.sin(t * 6), eo(t / 0.25))

        if t < HOOK_END:      # ------------- HOOK
            for j, sp in enumerate(hspr):
                x = (t - 0.08 - 0.22 * j) / 0.4
                paste(im, sp, W / 2 + dx, 780 + j * 175 + dy, 1.6 - 0.6 * eb(x), eo(x * 1.6))
            if he is not None:
                x = (t - 0.5) / 0.4; paste(im, rotate(he, 10 * math.sin(t * 4)), W / 2 + dx, 560 + dy, eb(x), eo(x * 2))
            if bub:
                paste(im, bub[0], W / 2 + dx, 1290 + dy, eb((t - 0.35) / 0.35), eo((t - 0.35) / 0.2))
                if t > 1.3: paste(im, stamp, 800 + dx, 1130 + dy, 2.2 - 1.2 * eo((t - 1.3) / 0.2), 1)
            if t > 0.9: paste(im, watch, W / 2, 1580 if bub else 1320, 1 + 0.04 * math.sin(t * 8), eo((t - 0.9) / 0.3))
        else:                 # ------------- BODY
            x = (tr / 0.45) if (k > 0 and a0 > HOOK_END + 0.01) else ((t - HOOK_END) / 0.5)
            out_a = min(1, (a1 - t) / 0.22) if k < len(S) - 1 else 1
            mode = k % 3; cy = 720
            if k == len(S) - 1: cy = 640
            if mode == 0: paste(im, cards[k], W / 2 + dx, cy + dy, 0.6 + 0.4 * eb(x), min(eo(x * 2), out_a))
            elif mode == 1: paste(im, cards[k], W / 2 + 800 * (1 - eo(x)) + dx, cy + dy, 1, min(eo(x * 2), out_a))
            else: paste(im, cards[k], W / 2 - 800 * (1 - eo(x)) + dx, cy + dy, 1, min(eo(x * 2), out_a))
            if lt is not None and t < CTA0:
                paste(im, lt, W / 2 - 1100 * (1 - eo((t - HOOK_END - 0.3) / 0.5)), 1655, 1, 1)
            for s0, s1, txt in stickers:
                if s0 <= t < s1 and t < CTA0:
                    u = (t - s0) / 0.22; fade = min(1, (s1 - t) / 0.15)
                    paste(im, sticker(txt), 760 + dx, 1170 + dy, eb(u) * (1 + 0.03 * math.sin(t * 10)), min(eo(u * 2), fade))
            if bub and secs[k][2].get("bubble"):   # message again, ring around the file ending
                bs = eb((tr - 0.35) / 0.4); paste(im, bub[0], W / 2 + dx, 1150 + dy, bs, eo((tr - 0.35) / 0.2))
                if tr > 1.0:
                    ex, ey = W / 2 + bub[1][0], 1150 + bub[1][1]; g = 1 + 0.10 * math.sin(t * 9)
                    ImageDraw.Draw(im).ellipse([ex - 72 * g, ey - 46 * g, ex + 72 * g, ey + 46 * g], outline=(230, 25, 25), width=11)
            if t >= CTA0:    # follow button + bell + tap
                u = (t - CTA0 - 0.6) / 0.4
                btn = fb if t < CLICK else fb2
                sc = eb(u) * (0.9 if CLICK <= t < CLICK + 0.12 else 1.0) * (1 + (0.04 * math.sin(t * 7) if t < CLICK else 0))
                paste(im, btn, W / 2, 1080, sc, eo(u * 2))
                if bell is not None and t > CLICK:
                    paste(im, rotate(bell, 18 * math.sin((t - CLICK) * 18) * math.exp(-(t - CLICK) * 2)), W / 2 + 300, 1060, eb((t - CLICK) / 0.3), 1)
                if CLICK - 0.4 < t < CLICK + 0.35:   # tap ring
                    rr = 30 + 160 * eo((t - CLICK + 0.4) / 0.75); al = int(200 * (1 - eo((t - CLICK + 0.4) / 0.75)))
                    d.ellipse([W / 2 + 120 - rr, 1110 - rr, W / 2 + 120 + rr, 1110 + rr], outline=(255, 255, 255, al), width=8)
            # karaoke captions
            for ch_ in chunks:
                c0 = times[ch_[0]][0]; c1 = times[ch_[-1]][1]
                if c0 - 0.05 <= t < c1 + 0.08 and t < CTA0 + 0.2 or (c0 - 0.05 <= t < c1 + 0.08 and ch_[0] >= len(swords) - 12):
                    sprs = []
                    for i in ch_:
                        nxt = times[i + 1][0] - 0.03 if (i + 1 < len(times) and i != ch_[-1]) else 1e9
                        now = times[i][0] - 0.03 <= t < nxt
                        sp = wsprite(i, "now" if now else "rest")
                        if now: sp = sp.resize((int(sp.width * 1.06), int(sp.height * 1.06)), Image.BILINEAR)
                        sprs.append(sp)
                    gap = 10; tw = sum(s.width for s in sprs) + gap * (len(sprs) - 1)
                    sc = min(1.0, 1020 / tw); pop_ = 0.8 + 0.2 * eb((t - c0 + 0.05) / 0.14)
                    hh = max(s.height for s in sprs); line = Image.new("RGBA", (tw, hh), (0, 0, 0, 0)); xx = 0
                    for s in sprs: line.alpha_composite(s, (xx, (hh - s.height) // 2)); xx += s.width + gap
                    cyc = 1430 if t < CTA0 else 1300
                    paste(im, line, W / 2 + dx * 0.5, cyc + dy * 0.5, sc * pop_, min(1, (t - c0 + 0.05) / 0.08))
                    break
        im.alpha_composite(handle, (W // 2 - handle.width // 2, 1790 - handle.height // 2))
        im.alpha_composite(credit, (W - credit.width - 18, 1880 - credit.height // 2))
        if k > 0 and tr < 0.14 and k % 3 == 0:
            im.alpha_composite(Image.new("RGBA", (W, H), (255, 255, 255, int(150 * (1 - tr / 0.14)))))
        if t < 0.12: im.alpha_composite(Image.new("RGBA", (W, H), (255, 255, 255, int(200 * (1 - t / 0.12)))))
        if TOTAL - t < 0.25:   # flash -> loops nicely back to the hook
            im.alpha_composite(Image.new("RGBA", (W, H), (255, 255, 255, int(200 * (1 - (TOTAL - t) / 0.25)))))
        return im.convert("RGB")

    if os.environ.get("STILLS"):
        for t in [float(x) for x in os.environ["STILLS"].split(",")]:
            frame(min(t, TOTAL - 0.01)).resize((360, 640)).save(f"{work}/still_{t}.png")
        print("stills in", work, "TOTAL", TOTAL, "HOOK_END", round(HOOK_END, 2), "sections", [round(a, 1) for a, _ in S]); return

    nf = int(TOTAL * FPS); tmp = f"{work}/tmp_video.mp4"
    pr = subprocess.Popen(["ffmpeg", "-loglevel", "error", "-y", "-f", "rawvideo", "-pix_fmt", "rgb24", "-s", f"{W}x{H}",
                           "-r", str(FPS), "-i", "-", "-vf",
                           "scale=1124:1998:flags=lanczos,crop=1080:1920:x='22+9*sin(t*1.3)+5*sin(t*2.9)':y='39+11*sin(t*1.1)+5*sin(t*3.7)',unsharp=5:5:0.4",
                           "-c:v", "libx264", "-crf", "16", "-preset", "medium", "-profile:v", "high", "-maxrate", "14M", "-bufsize", "20M",
                           "-pix_fmt", "yuv420p", tmp], stdin=subprocess.PIPE)
    for n_ in range(nf): pr.stdin.write(frame(n_ / FPS).tobytes())
    pr.stdin.close(); assert pr.wait() == 0
    os.replace(tmp, f"{work}/video.mp4")

    # ------------------------------------------------ audio mix: voice + music (ducked) + sfx
    if TEXT_MODE:
        run(f'ffmpeg -loglevel error -y -i "{work}/tight.wav" -af "highpass=f=80,afftdn=nf=-25,volume=2.2,alimiter=limit=0.9" -ar 44100 -ac 2 "{work}/voice.wav"')
    elif AI_VOICE:   # keep the narrator natural: no EQ, no denoise, no compression, only level
        run(f'ffmpeg -loglevel error -y -i "{work}/tight.wav" -af "highpass=f=60,loudnorm=I=-15:TP=-1.5:LRA=11" -ar 44100 -ac 2 "{work}/voice.wav"')
    else:
        run(f'ffmpeg -loglevel error -y -i "{work}/tight.wav" -af "highpass=f=80,afftdn=nf=-25,'
            f'acompressor=threshold=-20dB:ratio=3:attack=5:release=100,loudnorm=I=-14:TP=-1.5:LRA=9" -ar 44100 -ac 2 "{work}/voice.wav"')
    evj = {"sections": [a0 for a0, _ in S[1:]], "impact": [0.03], "pops": [s0 for s0, _, _ in stickers] + [HOOK_END + 0.1],
           "clicks": [CLICK]}
    json.dump(evj, open(f"{work}/events.json", "w"))
    run(f'python3 "{HERE}/music.py" "{work}/music.wav" {TOTAL} "{work}/events.json" {seed}')
    mvol = 0.95 if TEXT_MODE else float(spec.get("music_volume", 0.10))   # loud music buried the voice (27 Dec 2026)
    fxvol = 0.75 if TEXT_MODE else 0.35
    run(f'ffmpeg -loglevel error -y -i "{work}/voice.wav" -i "{work}/music.wav" -i "{work}/music.sfx.wav" -filter_complex '
        f'"[0]asplit=2[v][sc];[1]volume={mvol}[m];[m][sc]sidechaincompress=threshold=0.035:ratio=3:attack=30:release=500[md];'
        f'[2]volume={fxvol}[fx];[v][md][fx]amix=inputs=3:duration=longest:normalize=0,alimiter=limit=0.95[a]" -map "[a]" "{work}/mix.wav"')
    run(f'ffmpeg -loglevel error -y -i "{work}/video.mp4" -i "{work}/mix.wav" -map 0:v -map 1:a -c:v copy -c:a aac -b:a 192k '
        f'-shortest -movflags +faststart "{work}/final_tmp.mp4"')
    os.replace(f"{work}/final_tmp.mp4", out)
    fit_size(out, work, TOTAL)
    json.dump({"ai_voice": AI_VOICE, "rohit_voice": (not TEXT_MODE and not AI_VOICE), "seconds": TOTAL},
              open(out.rsplit(".", 1)[0] + ".meta.json", "w"))
    print("OK", out, TOTAL, os.path.getsize(out) // 1024, "KB", "AI_VOICE" if AI_VOICE else "")

def fit_size(out, work, dur, limit_mb=18.5):
    """jsDelivr serves GitHub files only up to 20 MB -> two-pass re-encode to fit"""
    if os.path.getsize(out) <= limit_mb * 1024 * 1024: return
    vk = int(limit_mb * 8192 / dur - 170)
    run(f'cd "{work}" && ffmpeg -loglevel error -y -i "{out}" -c:v libx264 -preset slower -b:v {vk}k -pass 1 -an -f null /dev/null && '
        f'ffmpeg -loglevel error -y -i "{out}" -c:v libx264 -preset slower -b:v {vk}k -pass 2 -c:a copy -movflags +faststart "{work}/fit.mp4"')
    os.replace(f"{work}/fit.mp4", out)

if __name__ == "__main__":
    if sys.argv[1] == "--fit":
        p_ = sys.argv[2]; d_ = float(subprocess.run(f'ffprobe -v error -show_entries format=duration -of csv=p=0 "{p_}"', shell=True, capture_output=True, text=True).stdout)
        os.makedirs(p_ + ".fitwork", exist_ok=True); fit_size(p_, p_ + ".fitwork", d_); print(os.path.getsize(p_) // 1024, "KB")
    else:
        main(sys.argv[1])
