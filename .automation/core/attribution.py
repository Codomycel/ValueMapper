"""The publishing scanner's attribution rule, for text the pipeline writes itself."""
import sys
from pathlib import Path

sys.path.append(str(Path(__file__).resolve().parents[2] / "tools"))
from security_scan import attribution  # noqa: E402,F401
