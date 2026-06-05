import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from src.sec_fetch import build_dataset


if __name__ == "__main__":
    build_dataset(ROOT / "data")
