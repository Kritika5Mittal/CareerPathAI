"""Application configuration for CareerPath AI."""

import os
from pathlib import Path
from dotenv import load_dotenv

BASE_DIR = Path(__file__).resolve().parent
load_dotenv(BASE_DIR / ".env")


class Config:
    """Central configuration loaded from environment variables with safe defaults."""

    SECRET_KEY = os.environ.get("FLASK_SECRET_KEY", "careerpath-hackathon-secret-key")
    DATABASE_PATH = os.environ.get("DATABASE_PATH", str(BASE_DIR / "careerpath.db"))
    GEMINI_API_KEY = os.environ.get("GEMINI_API_KEY", "").strip()
    GEMINI_MODEL = os.environ.get("GEMINI_MODEL", "gemini-2.5-flash").strip()

    @classmethod
    def ai_enabled(cls) -> bool:
        """Return True when a Gemini API key is configured."""
        return bool(cls.GEMINI_API_KEY)
