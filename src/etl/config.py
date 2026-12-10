"""Load settings for the pipeline. Import this before importing openelectricity."""
import os
from pathlib import Path

from dotenv import load_dotenv

ROOT = Path(__file__).resolve().parents[2]  # project root
load_dotenv(ROOT / ".env")     # OPENELECTRICITY_API_KEY only (see PLAN.md warning)
load_dotenv(ROOT / ".env.db")  # APP_DB_URL


def _require(name: str) -> str:
    value = os.getenv(name)
    if not value:
        raise RuntimeError(f"{name} is not set. Add it to .env or .env.db in {ROOT}")
    return value


OPENELECTRICITY_API_KEY = _require("OPENELECTRICITY_API_KEY")
DB_URL = _require("APP_DB_URL")
