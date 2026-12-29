#!/bin/bash
# One-time setup in a fresh session. Safe to run again.
set -e
pip install -q --break-system-packages faster-whisper librosa >/dev/null 2>&1 || true
if [ ! -f /tmp/fonts/NotoSansDevanagari/full/ttf/NotoSansDevanagari-Black.ttf ]; then
  mkdir -p /tmp/fonts && cd /tmp/fonts
  curl -sL -o nsd.zip "https://github.com/notofonts/devanagari/releases/download/NotoSansDevanagari-v2.006/NotoSansDevanagari-v2.006.zip"
  unzip -o -q nsd.zip
fi
python3 -c "from PIL import features; assert features.check('raqm'), 'Pillow needs raqm for Hindi'"
echo "reelkit ready"
pip install -q --break-system-packages kokoro-onnx soundfile scipy >/dev/null 2>&1 || true
mkdir -p /tmp/kokoro
[ -f /tmp/kokoro/kokoro-v1.0.onnx ] || curl -sL -o /tmp/kokoro/kokoro-v1.0.onnx https://github.com/thewh1teagle/kokoro-onnx/releases/download/model-files-v1.0/kokoro-v1.0.onnx
[ -f /tmp/kokoro/voices-v1.0.bin ] || curl -sL -o /tmp/kokoro/voices-v1.0.bin https://github.com/thewh1teagle/kokoro-onnx/releases/download/model-files-v1.0/voices-v1.0.bin
echo "narrator voice ready"
# smooth native-Hindi narrator (Piper, IndicTTS "Hindi Mono Male" data, IITM licence: royalty-free, derivative works distributable)
pip install -q --break-system-packages piper-tts >/dev/null 2>&1 || true
mkdir -p ~/.cache/piper
for ext in onnx onnx.json; do
  [ -f ~/.cache/piper/hi_IN-rohan-medium.$ext ] || curl -sfL -o ~/.cache/piper/hi_IN-rohan-medium.$ext "https://huggingface.co/rhasspy/piper-voices/resolve/main/hi/hi_IN/rohan/medium/hi_IN-rohan-medium.$ext"
done
echo "piper narrator ready"

# main narrator since 27 Dec 2026: Supertonic 3 (44.1 kHz natural Hindi)
pip install -q --break-system-packages supertonic >/dev/null 2>&1 || true
python3 -c "from supertonic import TTS; TTS(model='supertonic-3', auto_download=True)" >/dev/null 2>&1 && echo "supertonic narrator ready"
