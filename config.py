import os
from dotenv import load_dotenv

load_dotenv()

MONGO_URI = os.getenv("MONGO_URI", "").strip()
GEMINI_API_KEY = os.getenv("GEMINI_API_KEY", "").strip()
GEMINI_MODEL = os.getenv("GEMINI_MODEL", "gemini-3.5-flash").strip() or "gemini-3.5-flash"
SECRET_KEY = os.getenv("SECRET_KEY", "").strip()

ADMIN_NAME = os.getenv("ADMIN_NAME", "").strip()
ADMIN_EMAIL = os.getenv("ADMIN_EMAIL", "").strip()
ADMIN_PASSWORD = os.getenv("ADMIN_PASSWORD", "").strip()

LOAN_DAYS = 14
FINE_PER_DAY = 10
MAX_BORROW_LIMIT = 3

CATEGORIES = [
    "Programming",
    "Artificial Intelligence",
    "Machine Learning",
    "Computer Science",
    "Science",
    "Mathematics",
    "Fiction",
    "History",
    "Education",
    "General Knowledge",
]


def validate_required_config():
    missing = []
    if not MONGO_URI:
        missing.append("MONGO_URI")
    if not SECRET_KEY:
        missing.append("SECRET_KEY")
    if missing:
        raise RuntimeError(
            "Missing required environment variable(s): "
            + ", ".join(missing)
            + ". Copy .env.example to .env and fill them in."
        )


def gemini_configured():
    return bool(GEMINI_API_KEY)
