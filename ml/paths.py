from pathlib import Path
ROOT = Path(__file__).resolve().parents[1]
DATA_DIR = ROOT / "data"
BASE_CSV = DATA_DIR / "base_dataset.csv"          # original dataset (never modified)
MASTER_CSV = DATA_DIR / "master_dataset.csv"      # current training dataset (base + merged uploads)
UPLOAD_DIR = DATA_DIR / "uploads"                 # staged, validated uploads
MODELS_DIR = ROOT / "models"
ACTIVE_DIR = MODELS_DIR / "active"                # models currently used for predictions
ARCHIVE_DIR = MODELS_DIR / "archive"              # previous versions (for rollback)
STATUS_FILE = MODELS_DIR / "train_status.json"
LOG_FILE = MODELS_DIR / "train.log"
