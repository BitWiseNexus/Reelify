from pathlib import Path
import yaml
from dotenv import load_dotenv

_BASE = Path(__file__).resolve().parents[2]
_CONFIG_PATH = _BASE / "config.yaml"
_ENV_PATH = _BASE / ".env"

load_dotenv(_ENV_PATH)

_cfg: dict | None = None


def get_config() -> dict:
    global _cfg
    if _cfg is None:
        with open(_CONFIG_PATH, "r") as f:
            _cfg = yaml.safe_load(f)
    return _cfg


def cfg(section: str) -> dict:
    return get_config()[section]
