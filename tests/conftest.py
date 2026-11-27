import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
# Expõe bin/voice_core.py e o pacote tools/
for p in (ROOT, ROOT / "bin"):
    if str(p) not in sys.path:
        sys.path.insert(0, str(p))
