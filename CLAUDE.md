# Rohit's Instagram reels (@rohit_tec_legal)

Daily legal reels for advocates, law students and the public, in Hindi, posted to Instagram
account **rohit_tec_legal** (id 17841474775637019) through the **Windsor.ai** connector
(connector `instagram`, action `create_video_post`).

## Fixed rules from Rohit
- **SHARE FIRST (Rohit, 30 Dec 2026: "reels is hisab se banao ki log share karne par majboor ho jaayein, view bhi badhe"; method is up to Claude):**
  shares decide reach (Kashmir snow alert 26 Dec: 18,460 views, 231 shares; 0-share reels: 28-160 views). Among trending topics pick the one
  an ordinary Indian would forward to family/friends ("dekh, tere kaam ka hai"): money, safety, travel, rules/deadlines, scams, rights, proud
  Indian moments. Avoid foreign/party politics and pure reporting. Script: hook to "आप" naming who it is for, numbered checklist points, one
  screenshot-worthy takeaway card, then a share line naming whom to send it to ("…उसे ये वीडियो अभी भेजिए।", say "भेजिए", never "शेयर"),
  comment question, follow line. Caption line 2: "📲 <who> को ये रील ज़रूर भेजें", plus "📌 Save करें". Track results in state/performance.md.
- **Voice priority (Rohit, 9 Dec 2026):** 1) Rohit's own recording if he sends one; 2) otherwise a **narrator voice**
  (**`"voice": "tts:st:M5"`, `"tts_speed": 1.05`** since 29 Dec 2026: Supertonic 3, 44.1 kHz, clearly a different person, NOT Rohit.
  Rohit said on 27 Dec that the old Piper voice "clear nahi, ajeeb" sounded; main cause was loud music. Music stays at 0.10 (make_reel.py default),
  no EQ/denoise on the narrator. **Rohit approved M5 ("Awaaz 1") on 29 Dec 2026: always use it, don't change it unless he asks.** Piper `tts:piper:hi_IN-rohan-medium` is only a fallback;
  the old Kokoro voices `tts:hm_psi` sounded choppy/"atak atak" to Rohit, don't use them); text mode only if narration fails.
  Never imitate or clone Rohit's voice. Reels with the narrator voice are posted with `is_ai_generated: true`
  (Instagram AI label) and the credit line says "AI voice" (make_reel.py does this; see `<out>.meta.json`).
- **Retention style:** first 2–4 s = big hook text (question/shock line) with emoji + impact sound; then cards that
  change every 4–7 s with different transitions, gold "sticker" pop-ups for every number/section, word-by-word
  captions, camera shake on hits, follow-button tap animation at the end, flash at the very end so the loop restarts.
  Scripts should open with the hook sentence directly (no "नमस्कार" first) and keep reels 30–55 s.
- **ONLY 1 REEL A DAY — never more than one (Rohit, 15 Dec 2026; replaces the old 3 reels at 8/13/19).** **Post when it trends (Rohit, 27 Dec 2026):**
  as soon as something big is trending in India or the world, make and post the reel right then; no fixed posting time. One scheduled task checks
  at 09:23, 12:23, 15:23 and 18:23 IST, makes AND posts; the 18:23 run always posts if nothing went out that day. The 19:00 posting task is OFF.
  After posting, write `state/posting/YYYY-MM-DD-posted.json` with `"already_posted": true`; check it and Windsor get_action_history before any post.
  Comment replies: **STOPPED (Rohit, 16 Dec 2026)** — comments task and old 3-reels evening task are both disabled to save usage. Only the trending-check task runs. Don't re-enable without Rohit asking.
- **Goal (Rohit, 15 Dec 2026):** good views AND comments; whoever starts watching must watch to the end; voice must be clear.
  End every script with one short question inviting comments ("आपकी राय क्या है? कमेंट में बताइए।") before the follow line,
  and put a comment question in the caption too.
- Voice lessons: "शेयर" is heard as "शेर"; "पैसा वापस। न मिले" was heard as "पैसा वापस ना मिले" (meaning flipped) — rephrase such spots.
- **Content (Rohit, 27 Dec 2026, replaces earlier content rules):** the reel is ALWAYS about what is trending right now in India or
  the world, whatever the subject (sports, films, viral topics, tech, money, weather, crime, courts, world…). Law explainers or
  judgments only when they are themselves trending. Facts must be verified; stay politically neutral; never re-upload others' videos.
- **Voice clarity (Rohit, 11 Dec 2026):** avoid acronyms (NIA, AIIMS…) and sound-alike words in scripts, and check `work/voice.wav` with faster_whisper against the script before pushing.
- **Look (Rohit, 11 Dec 2026: old videos "attractive nahi")**: v3 design (dark glass cards, red kicker pill, big yellow
  captions with highlighted word). Use DIFFERENT topic-relevant Unsplash photos per section every day (e.g. handcuffs,
  jail corridor, police tape) — not the same few assets/photos. Check stills critically before the full render.
- **Photos must match the actual news (Rohit, 11 Dec 2026):** for each section use a photo of the REAL place/object in the
  story when a freely licensed one exists — e.g. the actual court building (Delhi High Court, Rajasthan HC), the jail,
  the city, the hospital, the monument — from Wikimedia Commons (check the licence is CC-BY/CC-BY-SA/CC0/public domain;
  add the author to the credit line) or Unsplash. Fall back to a generic Unsplash photo only when nothing real exists.
  Never use photos or video of real people (accused, politicians, celebrities), and never news-channel / agency photos
  or video clips (copyrighted).
- **Reel structure (Rohit, 11 Dec 2026) — every reel ~30 s (65–75 Hindi words), built so the viewer cannot leave:**
  0–3 s: dangerous/shocking HOOK line that stops the scroll (also the big hook text) •
  3–8 s: raise a QUESTION / open loop ("पर असली सवाल ये है…", "आगे जो हुआ वो चौंका देगा") •
  8–20 s: the real information (facts, fast cards) •
  20–26 s: the single MOST IMPORTANT point (the twist/verdict/takeaway) •
  26–30 s: memorable ending that loops back to the hook + follow line.
  Hold back the answer to the hook until 20–26 s; cut every filler word; one section/card per beat.
- **Photo match, voice, HD (Rohit, 27 Dec 2026):** every photo must make the viewer feel "this is about exactly this news": name what each
  section says and pick a photo showing that very place/object; before rendering, check each still against its line and replace any photo
  that could belong to some other story. Credit/caption must say file/symbolic photo when it isn't the event itself. Photos at least
  1275 px wide AND 2266 px tall after a 9:16 crop (make_reel.py prints WARNING if low-res: replace that photo). Best possible voice and
  sharpest HD picture every time; a viewer who starts must not be able to leave before the end. (make_reel.py tuned the same day:
  brighter, sharper photos, less dark overlay, clearer narrator EQ, lower music. Full render + size fit now takes ~10 min: run it in the background.)
- **Every reel is also posted as a Story** right after the reel (Windsor action `create_story`, same video_url; stories must be 3–60 s, so keep reels under 60 s).
- Make them as attractive as possible: real high-quality photos behind every section, animation, word-by-word captions,
  cinematic background music (original, made by `reelkit/music.py` — never copyrighted songs).
- Remove hesitations/long pauses from his recording (make_reel.py does this automatically).
- Good-quality photos only (Unsplash at w=4000, or the ones in `assets/photos/`). No photos of real people/politicians.
- Every caption ends with relevant hashtags (8–12), mixing Hindi-audience and legal tags.
- Facts must be checked against a reliable source (judgment text, LiveLaw, Bar & Bench, official sites) before scripting.
  Never invent case names, sections or dates.
- Talk to Rohit in simple Hinglish. He is not technical: give step-by-step, short instructions.

## If Rohit does not send recordings (his instruction, 9 Dec 2026)
Rohit cannot always record. Then build the reel with the **narrator voice**: spec `"voice": "tts:st:M5"`, `"tts_speed": 1.05`. Add `"hook": {"lines": [["…","white"],["…","yellow"]], "emoji": "🚨"}`,
`"badge_emoji"`, and an `"emoji"` per section (see specs/). Name it `YYYY-MM-DD-HHMM-topic-ai.mp4`.
Last-resort **text mode** (no narration): same script as animated text, starting with a real clip of Rohit's own voice:
`"voice": null, "intro_voice": "assets/voice/intro_namaste_only.wav", "intro_text": "नमस्कार दोस्तों"`
(for news reels you may use `assets/voice/intro_namaskar.wav` + `"intro_text": "नमस्कार दोस्तों, आज की ताज़ा खबर।"`).
Never generate, clone or imitate his voice for anything he did not actually record.
File naming: build the text version as `YYYY-MM-DD-HHMM-topic-text.mp4` in advance; if his recording arrives,
build `YYYY-MM-DD-HHMM-topic-voice.mp4`. Posting tasks post -voice if it exists on jsDelivr, else -ai (with is_ai_generated true), else -text.
Avoid symbols like ➜ ✗ ● ✓ in card text (the font has no glyph → empty box); use words or • only.

## OLD daily workflow (3 reels/day — NO LONGER USED since 15 Dec 2026; now 1 reel/day, see top)
1. `git clone` this repo (if not present) and run `bash reelkit/setup.sh`.
2. Research and write **3 scripts** for tomorrow (each 35–55 seconds when read, ~90–115 words):
   - 8:00 — latest / trending news (any topic). Build it LAST in the evening run (freshest news).
   - 13:00 — BNS / IPC / BNSS / CrPC / BSA explainer.
   - 19:00 — a recent court judgment, or trending news if something big is trending.
   Each script starts with a hook line, ends with "ऐसी ही कानूनी जानकारी के लिए फॉलो करें, रोहित टेक लीगल।"
   Write in Devanagari, short sentences, end sentences with । or ?
3. Immediately build the 3 **narrator-voice (-ai)** reels (see above), push them, and create the 3 posting tasks for tomorrow
   (step 7) so posting happens even if Rohit never records.
   Then send the 3 scripts to Rohit (SendUserMessage + PushNotification) and ask him to record each as a separate
   WhatsApp voice note and attach them in that chat, in order (Reel 1, 2, 3).
4. When recordings arrive: for each, write a spec JSON (see `reelkit/example-spec.json`) — sections every 5–9 seconds,
   each with a strong photo and a short card (2–4 lines). Then:
   `STILLS=1,10,20,30 python3 reelkit/make_reel.py spec.json` → look at the stills → full render
   `python3 reelkit/make_reel.py spec.json`.
5. Copy each final mp4 into the repo root as `YYYY-MM-DD-HHMM-topic-voice.mp4` (or `-text.mp4`), commit and push
   (`git -c push.negotiate=true push`). Public URL for Instagram:
   `https://cdn.jsdelivr.net/gh/rc87207-cmd/reels@main/<file>.mp4` (check it returns `content-type: video/mp4`).
   jsDelivr caches `@main` — if a file with the same name changed, use a new file name. If a fresh file keeps
   returning 403, purge it: `curl -s https://purge.jsdelivr.net/gh/rc87207-cmd/reels@main/<file>.mp4`, then re-check.
6. Send the 3 reels to Rohit for a look.
7. Create 3 one-shot scheduled tasks (run_once_at next day 08:00, 13:00, 19:00 `[Asia/Kolkata]`), each with a
   standalone prompt: first `curl -sI` the jsDelivr URL of the `-voice.mp4` file; if it returns 200 + video/mp4 use it,
   otherwise the `-ai.mp4` (then add `is_ai_generated: true`), otherwise `-text.mp4`. Then call Windsor `execute_action` connector `instagram`, account `17841474775637019`,
   action `create_video_post`, params `{video_url, caption, share_to_feed: true, thumb_offset: 2000}`; then
   `create_story` with `{video_url}` (same file); then confirm both are live and notify Rohit.
   If a slot time has already passed when the reels are ready, post that reel right away instead.

## Finding photos
- Best way: WebSearch `unsplash <topic> photo` with allowed_domains ["unsplash.com"], then WebFetch the returned
  `unsplash.com/s/photos/<topic>` link and ask for free images.unsplash.com/photo-... URLs (no faces). Preview at w=400 before use.
- `assets/photos/` has ready, licensed, high-res photos (Supreme Court building, gavels, lady justice, ballot box,
  signing documents, court pillars, law library).
- More: WebFetch `https://unsplash.com/s/photos/<topic>` and ask for `https://images.unsplash.com/photo-...` URLs
  (skip plus.unsplash.com — those are paid). Put the URL directly in the spec; make_reel downloads it at 4000px.
- Wikimedia Commons upload.wikimedia.org works but is often rate-limited (HTTP 429).

## Tools
- `reelkit/make_reel.py` — whole pipeline (whisper alignment, pause trimming, photos, animation, captions, music, mix).
- `reelkit/music.py out.wav seconds hit1,hit2,... seed` — original cinematic beat; change `music_seed` daily.
- Render takes ~4–5 minutes per 50-second reel.
