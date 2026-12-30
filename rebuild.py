"""Run every step again, in order: data -> table -> test -> app files -> base map -> survey check.

    python rebuild.py

Took 39 minutes on the small 2-core build computer, mostly the honest test. Uses data/raw/points_fresh.json if you downloaded it.
"""
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).parent
STEPS = ["src.build_table", "src.train", "src.rank_check", "src.make_app_data", "src.make_basemap", "src.snapshot_check", "src.survey_check"]

if __name__ == "__main__":
    if not (ROOT / "data" / "raw" / "city_cells").exists():
        STEPS.insert(0, "src.get_data")
    for step in STEPS:
        print(f"\n=== {step}", flush=True)
        subprocess.run([sys.executable, "-m", step], cwd=ROOT, check=True)
    print("\nDone. Start the app with:  python -m app.server")
