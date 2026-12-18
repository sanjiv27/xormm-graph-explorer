"""Project assets and output locations, relative to the checkout."""

from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
FACEBOOK = ROOT / "data" / "facebook_combined.txt.gz"
UI = ROOT / "ui"
DEMOS = ROOT / "demos"
RESULTS = ROOT / "results"
