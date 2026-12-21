"""Auction business logic: listing, bidding, auto start/end and winner selection."""
import math
import sqlite3
import uuid
from datetime import datetime, timedelta

import pandas as pd
from PIL import Image, UnidentifiedImageError

from config import (BASE_DIR, CATEGORIES, CONDITIONS, MAX_IMAGE_MB, UPLOAD_DIR)
from database import db, query_df, query_one
from utils import money, now_str, DT_FMT

PRODUCT_SQL = """
SELECT p.id, p.seller_id, u.username AS seller, p.title, p.description, p.category,
       p.item_condition, p.image_path, p.starting_price, p.min_increment,
       p.start_time, p.end_time, p.status, p.created_at,
       COALESCE(b.max_bid, p.starting_price) AS current_price,
       COALESCE(b.cnt, 0)     AS bid_count,
       COALESCE(b.bidders, 0) AS bidders
FROM products p
JOIN users u ON u.id = p.seller_id
LEFT JOIN (SELECT product_id, MAX(amount) AS max_bid, COUNT(*) AS cnt,
                  COUNT(DISTINCT bidder_id) AS bidders
           FROM bids GROUP BY product_id) b ON b.product_id = p.id
"""

SORTS = {
    "Ending soon": "p.end_time ASC",
    "Newly listed": "p.id DESC",
    "Price: low to high": "current_price ASC",
    "Price: high to low": "current_price DESC",
    "Most bids": "bid_count DESC, p.end_time ASC",
}


# ----------------------------------------------------------------- lifecycle
def _close_auction(conn, product_id: int) -> None:
    top = conn.execute(
        "SELECT bidder_id, amount FROM bids WHERE product_id=? "
        "ORDER BY amount DESC, created_at ASC, id ASC LIMIT 1", (product_id,)).fetchone()
    conn.execute("UPDATE products SET status='closed' WHERE id=?", (product_id,))
    if top:
        conn.execute(
            "INSERT OR IGNORE INTO winners(product_id,user_id,winning_amount,declared_at)"
            " VALUES (?,?,?,?)", (product_id, top["bidder_id"], top["amount"], now_str()))


def sync_auctions() -> int:
    """Start scheduled auctions, close ended ones and declare winners.
    Returns the number of auctions whose state changed."""
    now = now_str()
    pending = query_one(
        "SELECT COUNT(*) AS c FROM products WHERE (status='scheduled' AND start_time<=?)"
        " OR (status='active' AND end_time<=?)", (now, now))
    if not pending or not pending["c"]:
        return 0
    changed = 0
    with db() as conn:
        cur = conn.execute("UPDATE products SET status='active' "
                           "WHERE status='scheduled' AND start_time<=? AND end_time>?", (now, now))
        changed += cur.rowcount
        ended = conn.execute("SELECT id FROM products WHERE status IN ('active','scheduled')"
                             " AND end_time<=?", (now,)).fetchall()
        for row in ended:
            _close_auction(conn, row["id"])
            changed += 1
    return changed


# ------------------------------------------------------------------- queries
def list_products(search="", category="All", condition="All", status="active",
                  sort="Ending soon", seller_id=None) -> pd.DataFrame:
    where, params = [], []
    if status != "all":
        where.append("p.status = ?")
        params.append(status)
    if category != "All":
        where.append("p.category = ?")
        params.append(category)
    if condition != "All":
        where.append("p.item_condition = ?")
        params.append(condition)
    if seller_id is not None:
        where.append("p.seller_id = ?")
        params.append(seller_id)
    if search and search.strip():
        like = f"%{search.strip()}%"
        where.append("(p.title LIKE ? OR p.description LIKE ? OR p.category LIKE ?)")
        params += [like, like, like]
    sql = PRODUCT_SQL + (" WHERE " + " AND ".join(where) if where else "")
    sql += " ORDER BY " + SORTS.get(sort, SORTS["Ending soon"])
    return query_df(sql, params)


def get_product(product_id: int):
    df = query_df(PRODUCT_SQL + " WHERE p.id = ?", (int(product_id),))
    return None if df.empty else df.iloc[0].to_dict()


def min_next_bid(product: dict) -> float:
    if product["bid_count"] == 0:
        return float(product["starting_price"])
    return round(float(product["current_price"]) + float(product["min_increment"]), 2)


def bid_history(product_id: int) -> pd.DataFrame:
    return query_df(
        "SELECT b.id, b.bidder_id, u.username AS bidder, b.amount, b.created_at "
        "FROM bids b JOIN users u ON u.id=b.bidder_id WHERE b.product_id=? "
        "ORDER BY b.created_at, b.id", (int(product_id),))


def get_winner(product_id: int):
    return query_one("SELECT w.user_id, u.username, w.winning_amount, w.declared_at "
                     "FROM winners w JOIN users u ON u.id=w.user_id WHERE w.product_id=?",
                     (int(product_id),))


# ------------------------------------------------------------------- bidding
def place_bid(product_id: int, user_id: int, amount) -> tuple[bool, str]:
    try:
        amount = round(float(amount), 2)
    except (TypeError, ValueError):
        return False, "Enter a valid bid amount."
    if not math.isfinite(amount) or amount <= 0:
        return False, "Bid must be a positive number."
    try:
        with db() as conn:
            user = conn.execute("SELECT role,is_active FROM users WHERE id=?", (user_id,)).fetchone()
            if not user or not user["is_active"]:
                return False, "Your account is not active."
            if user["role"] != "buyer":
                return False, "Only buyer accounts can place bids."
            p = conn.execute("SELECT * FROM products WHERE id=?", (product_id,)).fetchone()
            if not p:
                return False, "Product not found."
            if p["status"] != "active" or p["end_time"] <= now_str():
                return False, "This auction is not open for bidding."
            if p["seller_id"] == user_id:
                return False, "You cannot bid on your own item."
            top = conn.execute("SELECT bidder_id, amount FROM bids WHERE product_id=? "
                               "ORDER BY amount DESC, id DESC LIMIT 1", (product_id,)).fetchone()
            if top:
                if top["bidder_id"] == user_id:
                    return False, "You are already the highest bidder."
                if amount <= top["amount"]:
                    return False, ("Your bid must be higher than the current highest bid "
                                   f"({money(top['amount'])}).")
                base, min_req = top["amount"], round(top["amount"] + p["min_increment"], 2)
            else:
                base = min_req = p["starting_price"]
            if amount < min_req - 1e-9:
                return False, f"Minimum acceptable bid is {money(min_req)}."
            if amount > max(base, 1) * 20:
                return False, "That bid is more than 20x the current price - please re-check the amount."
            conn.execute("INSERT INTO bids(product_id,bidder_id,amount,created_at) VALUES (?,?,?,?)",
                         (product_id, user_id, amount, now_str()))
        return True, f"Bid of {money(amount)} placed successfully!"
    except sqlite3.Error:
        return False, "The database is busy - please try again."


# ------------------------------------------------------------ product CRUD
def save_image(uploaded) -> str:
    """Validate and store an uploaded image; returns a path relative to the project."""
    if uploaded.size > MAX_IMAGE_MB * 1024 * 1024:
        raise ValueError(f"Image is larger than {MAX_IMAGE_MB} MB.")
    try:
        Image.open(uploaded).verify()
        uploaded.seek(0)
        img = Image.open(uploaded).convert("RGB")
    except (UnidentifiedImageError, OSError):
        raise ValueError("The uploaded file is not a valid image.")
    img.thumbnail((1000, 1000))
    name = f"{uuid.uuid4().hex}.jpg"
    img.save(UPLOAD_DIR / name, "JPEG", quality=88)
    return str((UPLOAD_DIR / name).relative_to(BASE_DIR))


def create_product(seller_id, title, description, category, condition, starting_price,
                   min_increment, start_time: datetime, end_time: datetime,
                   image_file=None) -> int:
    title, description = (title or "").strip(), (description or "").strip()
    errors = []
    if not 3 <= len(title) <= 100:
        errors.append("Title must be 3-100 characters.")
    if not 10 <= len(description) <= 2000:
        errors.append("Description must be 10-2000 characters.")
    if category not in CATEGORIES:
        errors.append("Choose a valid category.")
    if condition not in CONDITIONS:
        errors.append("Choose a valid condition.")
    try:
        starting_price, min_increment = float(starting_price), float(min_increment)
    except (TypeError, ValueError):
        errors.append("Prices must be numbers.")
        starting_price = min_increment = 0
    if not 1 <= starting_price <= 10_000_000:
        errors.append("Starting price must be between 1 and 1,00,00,000.")
    if not 0 < min_increment <= max(starting_price, 1):
        errors.append("Minimum increment must be positive and not larger than the starting price.")
    now = datetime.now()
    if start_time < now - timedelta(minutes=1):
        errors.append("Start time cannot be in the past.")
    if end_time <= start_time + timedelta(minutes=4):
        errors.append("The auction must run for at least 5 minutes.")
    if end_time > start_time + timedelta(days=30):
        errors.append("The auction cannot run for more than 30 days.")
    seller = query_one("SELECT role,is_active FROM users WHERE id=?", (seller_id,))
    if not seller or seller["role"] != "seller" or not seller["is_active"]:
        errors.append("Only active seller accounts can list items.")
    if errors:
        raise ValueError("\n".join(f"- {e}" for e in errors))
    image_path = save_image(image_file) if image_file is not None else None
    status = "scheduled" if start_time > now else "active"
    with db() as conn:
        cur = conn.execute(
            "INSERT INTO products(seller_id,title,description,category,item_condition,image_path,"
            "starting_price,min_increment,start_time,end_time,status,created_at)"
            " VALUES (?,?,?,?,?,?,?,?,?,?,?,?)",
            (seller_id, title, description, category, condition, image_path, starting_price,
             min_increment, start_time.strftime(DT_FMT), end_time.strftime(DT_FMT), status, now_str()))
        return cur.lastrowid


def update_product_details(product_id, seller_id, title, description, category, condition):
    title, description = title.strip(), description.strip()
    if not 3 <= len(title) <= 100 or not 10 <= len(description) <= 2000:
        raise ValueError("Title (3-100) and description (10-2000 characters) are required.")
    with db() as conn:
        cur = conn.execute(
            "UPDATE products SET title=?,description=?,category=?,item_condition=? "
            "WHERE id=? AND seller_id=? AND status IN ('active','scheduled')",
            (title, description, category, condition, product_id, seller_id))
        if cur.rowcount == 0:
            raise ValueError("Only your own live or upcoming listings can be edited.")


def extend_auction(product_id, seller_id, new_end: datetime):
    with db() as conn:
        p = conn.execute("SELECT end_time,start_time,status FROM products WHERE id=? AND seller_id=?",
                         (product_id, seller_id)).fetchone()
        if not p or p["status"] not in ("active", "scheduled"):
            raise ValueError("Only your own live or upcoming listings can be extended.")
        if new_end.strftime(DT_FMT) <= p["end_time"]:
            raise ValueError("New end time must be later than the current end time.")
        if new_end > datetime.strptime(p["start_time"], DT_FMT) + timedelta(days=30):
            raise ValueError("An auction cannot run for more than 30 days.")
        conn.execute("UPDATE products SET end_time=? WHERE id=?",
                     (new_end.strftime(DT_FMT), product_id))


def cancel_product(product_id: int, actor_id: int, is_admin=False):
    with db() as conn:
        p = conn.execute("SELECT seller_id,status FROM products WHERE id=?", (product_id,)).fetchone()
        if not p:
            raise ValueError("Product not found.")
        if not is_admin and p["seller_id"] != actor_id:
            raise ValueError("You can only cancel your own listings.")
        if p["status"] not in ("active", "scheduled"):
            raise ValueError("Only live or upcoming auctions can be cancelled.")
        n = conn.execute("SELECT COUNT(*) c FROM bids WHERE product_id=?", (product_id,)).fetchone()["c"]
        if n and not is_admin:
            raise ValueError("This auction already has bids - ask an administrator to cancel it.")
        conn.execute("UPDATE products SET status='cancelled' WHERE id=?", (product_id,))


def delete_product(product_id: int, seller_id: int):
    with db() as conn:
        p = conn.execute("SELECT seller_id FROM products WHERE id=?", (product_id,)).fetchone()
        if not p or p["seller_id"] != seller_id:
            raise ValueError("You can only delete your own listings.")
        n = conn.execute("SELECT COUNT(*) c FROM bids WHERE product_id=?", (product_id,)).fetchone()["c"]
        if n:
            raise ValueError("Listings with bids cannot be deleted.")
        conn.execute("DELETE FROM products WHERE id=?", (product_id,))


# ------------------------------------------------------- dashboards / reports
def user_bid_summary(user_id: int) -> pd.DataFrame:
    df = query_df(
        "SELECT p.id AS product_id, p.title, p.category, p.status, p.end_time, "
        "COUNT(*) AS my_bids, MAX(bd.amount) AS my_highest, "
        "(SELECT MAX(amount) FROM bids WHERE product_id=p.id) AS highest, "
        "w.user_id AS winner_id "
        "FROM bids bd JOIN products p ON p.id=bd.product_id "
        "LEFT JOIN winners w ON w.product_id=p.id "
        "WHERE bd.bidder_id=? GROUP BY p.id ORDER BY p.end_time DESC", (user_id,))
    if df.empty:
        return df.assign(outcome=pd.Series(dtype=str))

    def outcome(r):
        if r.status == "closed":
            return "🏆 Won" if r.winner_id == user_id else "Lost"
        if r.status == "cancelled":
            return "Cancelled"
        if r.status == "scheduled":
            return "Upcoming"
        return "🟢 Leading" if abs(r.my_highest - r.highest) < 1e-9 else "🔴 Outbid"
    df["outcome"] = df.apply(outcome, axis=1)
    return df


def user_bid_history(user_id: int) -> pd.DataFrame:
    return query_df("SELECT b.created_at, p.title, b.amount, p.status FROM bids b "
                    "JOIN products p ON p.id=b.product_id WHERE b.bidder_id=? "
                    "ORDER BY b.created_at DESC, b.id DESC", (user_id,))


def won_auctions(user_id: int) -> pd.DataFrame:
    return query_df("SELECT p.id AS product_id, p.title, p.category, u.username AS seller, "
                    "w.winning_amount, p.starting_price, w.declared_at FROM winners w "
                    "JOIN products p ON p.id=w.product_id JOIN users u ON u.id=p.seller_id "
                    "WHERE w.user_id=? ORDER BY w.declared_at DESC", (user_id,))


def seller_bids(seller_id: int) -> pd.DataFrame:
    return query_df("SELECT b.id, p.id AS product_id, p.title, u.username AS bidder, b.amount, "
                    "b.created_at, p.status FROM bids b JOIN products p ON p.id=b.product_id "
                    "JOIN users u ON u.id=b.bidder_id WHERE p.seller_id=? "
                    "ORDER BY b.created_at DESC, b.id DESC", (seller_id,))


def seller_sales(seller_id: int) -> pd.DataFrame:
    return query_df("SELECT p.id AS product_id, p.title, p.category, w.winning_amount, "
                    "u.username AS winner, w.declared_at FROM winners w "
                    "JOIN products p ON p.id=w.product_id JOIN users u ON u.id=w.user_id "
                    "WHERE p.seller_id=? ORDER BY w.declared_at DESC", (seller_id,))


def all_bids() -> pd.DataFrame:
    return query_df("SELECT b.id, b.created_at, p.id AS product_id, p.title, p.category, "
                    "u.username AS bidder, s.username AS seller, b.amount, p.status "
                    "FROM bids b JOIN products p ON p.id=b.product_id "
                    "JOIN users u ON u.id=b.bidder_id JOIN users s ON s.id=p.seller_id "
                    "ORDER BY b.created_at DESC, b.id DESC")


def all_winners() -> pd.DataFrame:
    return query_df("SELECT p.id AS product_id, p.title, p.category, s.username AS seller, "
                    "u.username AS winner, p.starting_price, w.winning_amount, w.declared_at "
                    "FROM winners w JOIN products p ON p.id=w.product_id "
                    "JOIN users u ON u.id=w.user_id JOIN users s ON s.id=p.seller_id "
                    "ORDER BY w.declared_at DESC")


def all_users() -> pd.DataFrame:
    return query_df("SELECT u.id, u.username, u.email, u.role, u.is_active, u.created_at, "
                    "(SELECT COUNT(*) FROM bids WHERE bidder_id=u.id) AS bids_placed, "
                    "(SELECT COUNT(*) FROM products WHERE seller_id=u.id) AS items_listed, "
                    "(SELECT COUNT(*) FROM winners WHERE user_id=u.id) AS auctions_won "
                    "FROM users u ORDER BY u.id")


def platform_stats() -> dict:
    return query_one(
        "SELECT (SELECT COUNT(*) FROM users WHERE role='buyer')  AS buyers, "
        "(SELECT COUNT(*) FROM users WHERE role='seller') AS sellers, "
        "(SELECT COUNT(*) FROM products WHERE status='active') AS live, "
        "(SELECT COUNT(*) FROM products WHERE status='scheduled') AS upcoming, "
        "(SELECT COUNT(*) FROM products WHERE status='closed') AS closed, "
        "(SELECT COUNT(*) FROM products) AS products, "
        "(SELECT COUNT(*) FROM bids) AS bids, "
        "(SELECT COALESCE(SUM(winning_amount),0) FROM winners) AS sales_value, "
        "(SELECT COUNT(*) FROM winners) AS sold")
