"""Sample datasets + demo database seeding.

    python seed.py            # create CSV datasets and seed an empty database
    python seed.py --reset    # delete the database and rebuild it from scratch
"""
import argparse
import random
from datetime import datetime, timedelta

import numpy as np
import pandas as pd

from config import DB_PATH, HISTORY_CSV, PRODUCTS_CSV
from database import db, init_db, query_one
from utils import DT_FMT

# title, description, category, condition, start price, increment, seller, start offset (h ago), duration (h)
CATALOG = [
    ("Apple iPhone 13 (128GB, Blue)", "Well-kept iPhone 13 with 89% battery health, original box and charger included. No scratches on the screen.", "Electronics", "Good", 25000, 500, "techhub", 20, 100),
    ("Sony WH-1000XM4 Headphones", "Industry-leading noise cancelling wireless headphones. Barely used, comes with carry case and cable.", "Electronics", "Like New", 8000, 250, "techhub", 10, 60),
    ("Dell Inspiron 15 Laptop (i5, 8GB, 512GB SSD)", "Reliable work laptop with Intel i5 11th gen, 8GB RAM and 512GB SSD. Windows 11 licensed, battery backup 4 hours.", "Electronics", "Good", 22000, 500, "techhub", 30, 120),
    ("Canon EOS 1500D DSLR Camera with Kit Lens", "24MP DSLR with 18-55mm lens, camera bag and 32GB card. Shutter count under 6000.", "Electronics", "Good", 15000, 500, "techhub", 5, 70),
    ("Samsung Galaxy Watch 4 (44mm)", "Smartwatch with heart-rate and sleep tracking, AMOLED display, magnetic charger included.", "Electronics", "Like New", 7000, 200, "techhub", 3, 30),
    ("Handloom Kanchipuram Silk Saree", "Pure silk saree with traditional zari border in maroon and gold. Unused, comes with matching blouse piece.", "Fashion", "New", 6000, 250, "vintage_vault", 12, 90),
    ("Levi's Genuine Leather Jacket (M)", "Classic black biker-style leather jacket, size medium. Soft leather, YKK zippers, fully lined.", "Fashion", "Good", 3500, 100, "vintage_vault", 8, 50),
    ("Ray-Ban Aviator Sunglasses", "Original Ray-Ban Aviator with gold frame and green G-15 lenses. Includes case and cleaning cloth.", "Fashion", "Like New", 3000, 100, "vintage_vault", 2, 5),
    ("Antique Brass Diya Collection (Set of 6)", "Hand-crafted antique brass diyas, various sizes, with a beautiful aged patina. Perfect for festivals or decor.", "Art & Collectibles", "Good", 2000, 100, "art_gallery_hub", 15, 80),
    ("Original Oil Painting - Charminar at Dusk", "Hand-painted oil on canvas, 24x30 inches, signed by the artist. Warm evening tones capturing Hyderabad's icon.", "Art & Collectibles", "New", 9000, 500, "art_gallery_hub", 6, 140),
    ("Vintage Indian Coins Set (1940-1970)", "Collector set of 40 circulated Indian coins from 1940 to 1970, stored in an album with notes.", "Art & Collectibles", "Fair", 4000, 200, "art_gallery_hub", 24, 96),
    ("Solid Teak Wood Study Table", "Sturdy teak study table with two drawers and cable cut-out. 4 ft x 2 ft. Minor surface marks only.", "Home & Furniture", "Good", 5000, 250, "vintage_vault", 18, 110),
    ("Philips Digital Air Fryer (4.1L)", "Healthy cooking with rapid air technology. Used a handful of times, all accessories present.", "Home & Furniture", "Like New", 3500, 150, "techhub", 9, 45),
    ("Hand-woven Jute Rug (5x7 ft)", "Eco-friendly hand-woven natural jute rug. Durable, easy to clean and ideal for living rooms.", "Home & Furniture", "New", 1800, 100, "art_gallery_hub", 1, 26),
    ("Firefox 21-Speed Mountain Bike", "26-inch mountain bike with front suspension and disc brakes. Recently serviced, new tyres fitted.", "Sports", "Good", 7000, 250, "vintage_vault", 14, 75),
    ("Yonex Badminton Racket Pair", "Two Yonex Nanoray graphite rackets with covers and 3 shuttle tubes. Strings recently replaced.", "Sports", "Like New", 1500, 50, "techhub", 4, 20),
    ("Complete Harry Potter Hardcover Set", "All seven books in hardcover with dust jackets. Pages clean, light shelf wear.", "Books", "Good", 3500, 150, "art_gallery_hub", 11, 85),
    ("GATE CSE Reference Books Bundle", "Set of 6 standard reference books for GATE Computer Science: algorithms, OS, DBMS, networks, TOC and discrete maths.", "Books", "Good", 1200, 50, "vintage_vault", 7, 55),
    ("22K Gold Plated Temple Necklace", "Elegant South-Indian temple design necklace with matching earrings. Never worn, in original box.", "Jewelry", "New", 4500, 200, "vintage_vault", 16, 100),
    ("Sterling Silver Anklets (92.5)", "Pair of handcrafted sterling silver anklets with tiny bells, hallmarked and polished.", "Jewelry", "New", 2500, 100, "art_gallery_hub", 6, 65),
    ("Nikon D5600 DSLR Camera (Body Only)", "Sharp 24MP DSLR with flip-out touchscreen and Wi-Fi. Gentle use, two batteries and charger.", "Electronics", "Like New", 28000, 500, "techhub", -10, 72),
    ("OnePlus 9 (8GB/128GB)", "Smooth AMOLED display, Hasselblad cameras and fast charging. Small scuff on the frame, otherwise perfect.", "Electronics", "Good", 18000, 500, "techhub", 140, 72),
    ("Hand-carved Wooden Chess Set", "Beautifully carved wooden chess pieces with a folding inlay board. A great gift for chess lovers.", "Art & Collectibles", "Good", 1500, 50, "art_gallery_hub", 130, 72),
    ("Adidas Ultraboost Running Shoes (UK 9)", "Comfortable cushioned running shoes, worn for a few runs only. Original box available.", "Fashion", "Like New", 2200, 100, "vintage_vault", 100, 48),
    ("HP Ink Tank Wireless Printer", "All-in-one printer, scanner and copier with wireless printing. Ink bottles included.", "Electronics", "Good", 7500, 250, "techhub", 160, 96),
    ("Rosewood 5-Shelf Bookcase", "Tall rosewood bookshelf with adjustable shelves, solid and heavy. Pick-up preferred.", "Home & Furniture", "Good", 6000, 250, "vintage_vault", 150, 96),
    ("Complete Cricket Kit (Bat, Pads, Gloves)", "English willow bat with full protective kit, suitable for club-level players. Kit bag included.", "Sports", "Good", 4200, 200, "techhub", 90, 60),
]


# ------------------------------------------------------------------ datasets
def write_products_csv() -> pd.DataFrame:
    cols = ["title", "description", "category", "item_condition", "starting_price",
            "min_increment", "seller", "start_offset_hours", "duration_hours"]
    df = pd.DataFrame(CATALOG, columns=cols)
    df.to_csv(PRODUCTS_CSV, index=False)
    return df


def generate_history(n_auctions: int = 700, seed: int = 42) -> pd.DataFrame:
    """Synthetic historical auction snapshots used to bootstrap the price model."""
    rng = np.random.default_rng(seed)
    base = {"Electronics": 14000, "Fashion": 3500, "Art & Collectibles": 5000,
            "Home & Furniture": 4500, "Sports": 4000, "Books": 2500, "Jewelry": 4000}
    cond = {"New": 1.0, "Like New": 0.85, "Good": 0.7, "Fair": 0.5}
    cats, conds = list(base), list(cond)
    rows = []
    for i in range(n_auctions):
        cat = cats[rng.integers(len(cats))]
        c = rng.choice(conds, p=[0.25, 0.30, 0.30, 0.15])
        value = base[cat] * cond[c] * rng.lognormal(0, 0.45)
        start = max(100.0, round(value * rng.uniform(0.4, 0.8) / 50) * 50)
        dur = int(rng.choice([24, 48, 72, 96, 120, 168]))
        final = round(max(start * 1.02, value * rng.uniform(0.9, 1.15)), 2)
        total_bids = int(np.clip(rng.normal(5 + (value / start - 1.4) * 1.5 + dur / 72, 3), 2, 30))
        total_bidders = int(np.clip(round(total_bids * rng.uniform(0.4, 0.8)), 1, total_bids))
        for p in (0.0, 0.1, 0.25, 0.4, 0.55, 0.7, 0.85, 0.95):
            bs = int(round(total_bids * p * rng.uniform(0.8, 1.1)))
            bd = min(bs, max(1, int(round(total_bidders * p * rng.uniform(0.8, 1.2))))) if bs else 0
            cur = start if bs == 0 else min(final, start + (final - start) * (p ** 1.5) * rng.uniform(0.8, 1.1))
            rows.append(dict(auction_id=f"h{i:04d}", category=cat, item_condition=c,
                             starting_price=start, duration_hours=dur, progress=p,
                             bids_so_far=bs, bidders_so_far=bd, current_price=round(cur, 2),
                             final_price=final, total_bids=total_bids, total_bidders=total_bidders))
    df = pd.DataFrame(rows)
    df.to_csv(HISTORY_CSV, index=False)
    return df


def ensure_datasets() -> None:
    if not PRODUCTS_CSV.exists():
        write_products_csv()
    if not HISTORY_CSV.exists():
        generate_history()


# ------------------------------------------------------------------ database
def seed_database() -> bool:
    """Populate an empty database with demo users, auctions and bids."""
    from auth import create_user
    from auction import sync_auctions

    init_db()
    if query_one("SELECT COUNT(*) AS c FROM users")["c"] > 0:
        return False
    ensure_datasets()

    create_user("admin", "admin@auctionhub.local", "Admin@123", "admin")
    ids = {}
    for name in ("techhub", "vintage_vault", "art_gallery_hub"):
        ids[name] = create_user(name, f"{name}@example.com", "Pass@1234", "seller")
    buyers = {"alice": "Electronics,Books", "bob": "Sports,Electronics",
              "charlie": "Art & Collectibles,Home & Furniture", "diana": "Fashion,Jewelry",
              "eric": "Electronics", "farah": "Books,Art & Collectibles"}
    normal = []
    for name, interests in buyers.items():
        ids[name] = create_user(name, f"{name}@example.com", "Pass@1234", "buyer", interests.split(","))
        normal.append(ids[name])
    shills = [create_user("bidmaster99", "bidmaster99@example.com", "Pass@1234", "buyer"),
              create_user("dealhunter77", "dealhunter77@example.com", "Pass@1234", "buyer")]

    rng = random.Random(7)
    now = datetime.now()
    catalog = pd.read_csv(PRODUCTS_CSV)
    for _, r in catalog.iterrows():
        start_t = now - timedelta(hours=float(r.start_offset_hours))
        end_t = start_t + timedelta(hours=float(r.duration_hours))
        status = "scheduled" if start_t > now else "active"
        with db() as conn:
            pid = conn.execute(
                "INSERT INTO products(seller_id,title,description,category,item_condition,image_path,"
                "starting_price,min_increment,start_time,end_time,status,created_at) "
                "VALUES (?,?,?,?,?,NULL,?,?,?,?,?,?)",
                (ids[r.seller], r.title, r.description, r.category, r.item_condition,
                 float(r.starting_price), float(r.min_increment), start_t.strftime(DT_FMT),
                 end_t.strftime(DT_FMT), status, start_t.strftime(DT_FMT))).lastrowid
        if status == "scheduled":
            continue
        _seed_bids(pid, r, start_t, end_t, min(now, end_t), normal, shills, rng)
    sync_auctions()
    return True


def _seed_bids(pid, r, start_t, end_t, until, normal, shills, rng):
    horizon = (until - start_t).total_seconds()
    ended = end_t <= datetime.now()
    n = rng.randint(1, 3) if horizon < 3 * 3600 else rng.randint(3, 8)
    fracs = sorted(rng.uniform(0.02, 0.9) for _ in range(max(n - 2, 0))) if ended else \
        sorted(rng.uniform(0.02, 1.0) for _ in range(n))
    if ended:
        fracs += [rng.uniform(0.93, 0.995), rng.uniform(0.96, 0.999)]
    events = [(start_t + timedelta(seconds=f * horizon), "n") for f in fracs]
    # planted anomaly: two linked accounts ping-pong the price on one seller's items
    if r.seller == "techhub" and horizon > 6 * 3600 and rng.random() < 0.85:
        t0 = start_t + timedelta(seconds=rng.uniform(0.1, 0.5) * horizon)
        for k in range(rng.randint(5, 7)):
            t0 += timedelta(seconds=rng.uniform(40, 120))
            events.append((t0, "s"))
    events.sort(key=lambda e: e[0])

    start, inc = float(r.starting_price), float(r.min_increment)
    target, cur, last, k, shill_i, rows = start * rng.uniform(1.3, 2.1), None, None, 0, 0, []
    for ts, kind in events:
        if kind == "s":
            bidder = shills[shill_i % 2]
            shill_i += 1
            amount = start if cur is None else cur + inc
        else:
            choices = [b for b in normal if b != last] or normal
            bidder = rng.choice(choices)
            if cur is None:
                amount = start + inc * rng.randint(0, 2)
            else:
                pos = (ts - start_t).total_seconds() / (end_t - start_t).total_seconds()
                desired = start + (target - start) * (pos ** 1.5) * rng.uniform(0.85, 1.1)
                amount = max(cur + inc, start + round((desired - start) / inc) * inc)
        cur, last, k = round(amount, 2), bidder, k + 1
        rows.append((pid, bidder, cur, ts.strftime(DT_FMT)))
    with db() as conn:
        conn.executemany("INSERT INTO bids(product_id,bidder_id,amount,created_at) VALUES (?,?,?,?)", rows)


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--reset", action="store_true", help="delete and rebuild the database")
    args = ap.parse_args()
    if args.reset:
        for suffix in ("", "-wal", "-shm"):
            p = DB_PATH.with_name(DB_PATH.name + suffix)
            if p.exists():
                p.unlink()
    write_products_csv()
    generate_history()
    print("Database seeded." if seed_database() else "Database already contains data (use --reset).")
