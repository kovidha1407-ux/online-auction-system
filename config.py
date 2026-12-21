"""Central configuration for the Online Auction System."""
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent
DATA_DIR = BASE_DIR / "data"
IMAGE_DIR = BASE_DIR / "images"
UPLOAD_DIR = IMAGE_DIR / "uploads"
PLACEHOLDER_DIR = IMAGE_DIR / "placeholders"

DB_PATH = DATA_DIR / "auction.db"
PRODUCTS_CSV = DATA_DIR / "sample_products.csv"
HISTORY_CSV = DATA_DIR / "historical_auctions.csv"

APP_TITLE = "AuctionHub"
CURRENCY = "₹"

CATEGORIES = ["Electronics", "Fashion", "Art & Collectibles", "Home & Furniture",
              "Sports", "Books", "Jewelry"]
CONDITIONS = ["New", "Like New", "Good", "Fair"]

MAX_IMAGE_MB = 5
SYNC_INTERVAL = "10s"          # how often live auctions are auto started/ended

for _d in (DATA_DIR, UPLOAD_DIR, PLACEHOLDER_DIR):
    _d.mkdir(parents=True, exist_ok=True)
