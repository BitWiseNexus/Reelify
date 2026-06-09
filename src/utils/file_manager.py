import shutil
from pathlib import Path

BASE = Path(__file__).resolve().parents[2]
TEMP_DIR = BASE / "temp"
OUTPUT_DIR = BASE / "output"
DATA_DIR = BASE / "data"


def ensure_dirs() -> None:
    for d in (TEMP_DIR, OUTPUT_DIR, DATA_DIR):
        d.mkdir(parents=True, exist_ok=True)


def temp_path(filename: str) -> Path:
    TEMP_DIR.mkdir(parents=True, exist_ok=True)
    return TEMP_DIR / filename


def output_path(filename: str) -> Path:
    OUTPUT_DIR.mkdir(parents=True, exist_ok=True)
    return OUTPUT_DIR / filename


def data_path(filename: str) -> Path:
    DATA_DIR.mkdir(parents=True, exist_ok=True)
    return DATA_DIR / filename


def clean_temp() -> None:
    if TEMP_DIR.exists():
        shutil.rmtree(TEMP_DIR)
    TEMP_DIR.mkdir(parents=True, exist_ok=True)
