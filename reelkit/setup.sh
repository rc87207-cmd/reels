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
