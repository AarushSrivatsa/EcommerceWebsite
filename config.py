import os
from pathlib import Path
from dotenv import load_dotenv

load_dotenv()

DATABASE_URL = os.getenv("DATABASE_URL", "").strip()
GROQ_API_KEY = os.getenv("GROQ_API_KEY", "").strip()
TAVILY_API_KEY = os.getenv("TAVILY_API_KEY", "").strip()
SUPABASE_URL = os.getenv("SUPABASE_URL", "").rstrip("/")
SUPABASE_SERVICE_KEY = os.getenv("SUPABASE_SERVICE_KEY", "").strip()

IMAGES_BUCKET = os.getenv("IMAGES_BUCKET", "images")
VIDEOS_BUCKET = os.getenv("VIDEOS_BUCKET", "videos")
AUDIOS_BUCKET = os.getenv("AUDIOS_BUCKET", "audios")
SUPABASE_BUCKETS_PUBLIC = os.getenv("SUPABASE_BUCKETS_PUBLIC", "true").lower() == "true"
SIGNED_URL_SECONDS = int(os.getenv("SIGNED_URL_SECONDS", "3600"))

OUTPUT_DIR = Path(os.getenv("OUTPUT_DIR", "/tmp/studio"))
PHONON_MODEL_PATH = os.getenv("PHONON_MODEL_PATH", "hf://gradium/phonon-31m-en")
PHONON_QUANT = os.getenv("PHONON_QUANT", "q8")
PHONON_VOICE = os.getenv("PHONON_VOICE", "Zoey")
RENDER_WIDTH = int(os.getenv("RENDER_WIDTH", "1280"))
RENDER_HEIGHT = int(os.getenv("RENDER_HEIGHT", "720"))
RENDER_FPS = int(os.getenv("RENDER_FPS", "24"))

def validate_config():
    missing = [name for name, value in (
        ("DATABASE_URL", DATABASE_URL),
        ("GROQ_API_KEY", GROQ_API_KEY),
        ("SUPABASE_URL", SUPABASE_URL),
        ("SUPABASE_SERVICE_KEY", SUPABASE_SERVICE_KEY),
    ) if not value]
    if missing:
        raise RuntimeError("Missing required environment variables: " + ", ".join(missing))
