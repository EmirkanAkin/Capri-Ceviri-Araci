import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "src"))

# Birçok test dosyasının kullandığı ortak fixture'lar; dosyalar bunları ayrıca içe aktarmaz.
from test_app import fake_ollama  # noqa: E402,F401
from test_local_llm import fake_runtime  # noqa: E402,F401
