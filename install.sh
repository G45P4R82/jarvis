#!/usr/bin/env bash
# J.A.R.V.I.S — instalação automática para Ubuntu 24.04 / Wayland
# Uso: bash install.sh
set -euo pipefail

cd "$(dirname "$0")"
PROJECT_DIR="$(pwd)"

msg() { printf "\n\e[36m▶ %s\e[0m\n" "$*"; }
err() { printf "\n\e[31m✗ %s\e[0m\n" "$*" >&2; }
ok()  { printf "\e[32m✓ %s\e[0m\n" "$*"; }

# ---------- 1. Pacotes de sistema ----------
msg "Instalando dependências do sistema (precisa sudo)…"
sudo apt-get update
sudo apt-get install -y \
    sox wl-clipboard wtype libnotify-bin \
    ffmpeg libportaudio2 portaudio19-dev \
    wev alsa-utils \
    python3-venv python3-pip \
    curl
ok "Pacotes OK"

# ---------- 2. Python venv ----------
msg "Criando ambiente Python isolado…"
if [ ! -d .venv ]; then
    python3 -m venv .venv
fi
./.venv/bin/pip install --upgrade pip
./.venv/bin/pip install \
    faster-whisper sounddevice numpy \
    anthropic json5 psutil \
    kivy \
    piper-tts \
    feedparser beautifulsoup4 paho-mqtt pyyaml
ok "Python deps OK"

# ---------- 3. Fix av/faster-whisper ----------
msg "Travando versão compatível de 'av' (faster-whisper exige <14)…"
./.venv/bin/pip install 'av==13.1.0'
ok "av OK"

# ---------- 4. Modelo Whisper ----------
msg "Baixando modelo Whisper small (~460MB, só na 1ª vez)…"
./.venv/bin/python -c "
from faster_whisper import WhisperModel
import os
dst = os.path.join('$PROJECT_DIR', 'models', 'whisper')
os.makedirs(dst, exist_ok=True)
m = WhisperModel('small', device='cpu', compute_type='int8', download_root=dst)
print('OK')
"
ok "Whisper OK"

# ---------- 5. Voz Piper (PT-BR cadu-medium) ----------
msg "Baixando voz Piper PT-BR (cadu-medium ~63MB)…"
mkdir -p models/piper
BASE="https://huggingface.co/rhasspy/piper-voices/resolve/main/pt/pt_BR/cadu/medium"
if [ ! -f models/piper/pt_BR-cadu-medium.onnx ]; then
    curl -sL -o models/piper/pt_BR-cadu-medium.onnx "$BASE/pt_BR-cadu-medium.onnx"
    curl -sL -o models/piper/pt_BR-cadu-medium.onnx.json "$BASE/pt_BR-cadu-medium.onnx.json"
fi
ok "Piper OK"

# ---------- 6. Fontes JARVIS ----------
msg "Baixando fontes (Orbitron + JetBrains Mono)…"
mkdir -p assets/fonts
BASE="https://raw.githubusercontent.com/google/fonts/main/ofl"
[ -f assets/fonts/Orbitron.ttf ] || curl -sL -o assets/fonts/Orbitron.ttf \
    "$BASE/orbitron/Orbitron%5Bwght%5D.ttf"
[ -f assets/fonts/JetBrainsMono.ttf ] || curl -sL -o assets/fonts/JetBrainsMono.ttf \
    "$BASE/jetbrainsmono/JetBrainsMono%5Bwght%5D.ttf"
ok "Fontes OK"

# ---------- 7. Config inicial ----------
if [ ! -f config.toml ]; then
    msg "Criando config.toml a partir do exemplo…"
    cp config.example.toml config.toml
    ok "config.toml criado — EDITE e defina seu provider/API key em [llm]"
else
    ok "config.toml já existe (não sobrescrevendo)"
fi

# ---------- 8. Atalhos GNOME (opcional) ----------
if command -v gsettings >/dev/null 2>&1; then
    msg "Configurando atalhos globais GNOME (F2 / Shift+F2)…"
    SCHEMA="org.gnome.settings-daemon.plugins.media-keys"
    BASE="/org/gnome/settings-daemon/plugins/media-keys/custom-keybindings"
    gsettings set $SCHEMA custom-keybindings \
        "['$BASE/jarvis-dictate/', '$BASE/jarvis-ask/']" || true
    gsettings set org.gnome.settings-daemon.plugins.media-keys.custom-keybinding:$BASE/jarvis-dictate/ name 'Jarvis Dictate'
    gsettings set org.gnome.settings-daemon.plugins.media-keys.custom-keybinding:$BASE/jarvis-dictate/ command "$PROJECT_DIR/bin/voice-dictate"
    gsettings set org.gnome.settings-daemon.plugins.media-keys.custom-keybinding:$BASE/jarvis-dictate/ binding 'F2'
    gsettings set org.gnome.settings-daemon.plugins.media-keys.custom-keybinding:$BASE/jarvis-ask/ name 'Jarvis Conversa'
    gsettings set org.gnome.settings-daemon.plugins.media-keys.custom-keybinding:$BASE/jarvis-ask/ command "$PROJECT_DIR/bin/voice-stream"
    gsettings set org.gnome.settings-daemon.plugins.media-keys.custom-keybinding:$BASE/jarvis-ask/ binding '<Shift>F2'
    ok "Atalhos GNOME OK"
fi

# ---------- 9. .desktop ----------
msg "Criando entrada no menu de aplicativos…"
DESKTOP_DIR="$HOME/.local/share/applications"
mkdir -p "$DESKTOP_DIR"
cat > "$DESKTOP_DIR/jarvis.desktop" <<EOF
[Desktop Entry]
Type=Application
Name=J.A.R.V.I.S
Comment=Voice assistant with STT + LLM + TTS (PT-BR)
Exec=$PROJECT_DIR/bin/voice-gui
Icon=audio-input-microphone
Terminal=false
Categories=Utility;AudioVideo;
Keywords=voice;ditado;whisper;piper;jarvis;
EOF
ok ".desktop criado"

cat <<EOF

╔══════════════════════════════════════════════════════════════╗
║                                                              ║
║   J.A.R.V.I.S instalado com sucesso                          ║
║                                                              ║
║   Próximos passos:                                           ║
║   1. Edite config.toml e configure seu provider LLM          ║
║      (ou export OPENAI_API_KEY no seu .bashrc/.zshrc)        ║
║   2. Rode:  ./bin/voice-gui                                  ║
║      Ou procure "J.A.R.V.I.S" no menu de aplicativos         ║
║   3. Atalhos: F2 = ditar, Shift+F2 = conversa fluida         ║
║   4. (Opcional) descubra seu homelab:                        ║
║      ./bin/jarvis-discover                                   ║
║      mv homelab/inventory.suggested.yaml \\                  ║
║         homelab/inventory.yaml                               ║
║                                                              ║
╚══════════════════════════════════════════════════════════════╝

EOF
