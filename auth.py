"""User registration, login and password hashing (PBKDF2-HMAC-SHA256 + salt)."""
import hashlib
import hmac
import os
import re
import sqlite3

from config import CATEGORIES
from database import db, query_one
from utils import now_str

ITERATIONS = 120_000
USERNAME_RE = re.compile(r"^[A-Za-z0-9_]{3,20}$")
EMAIL_RE = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")


def hash_password(password: str, salt: str | None = None) -> tuple[str, str]:
    salt = salt or os.urandom(16).hex()
    digest = hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"),
                                 bytes.fromhex(salt), ITERATIONS)
    return digest.hex(), salt


def verify_password(password: str, stored_hash: str, salt: str) -> bool:
    return hmac.compare_digest(hash_password(password, salt)[0], stored_hash)


def validate_registration(username, email, password, confirm, role) -> list[str]:
    errors = []
    if not USERNAME_RE.match(username or ""):
        errors.append("Username must be 3-20 characters: letters, digits or underscore.")
    if not EMAIL_RE.match(email or ""):
        errors.append("Enter a valid email address.")
    if len(password or "") < 8 or not re.search(r"[A-Za-z]", password or "") \
            or not re.search(r"\d", password or ""):
        errors.append("Password must be at least 8 characters with a letter and a digit.")
    if password != confirm:
        errors.append("Passwords do not match.")
    if role not in ("buyer", "seller"):
        errors.append("Choose Buyer or Seller.")
    return errors


def create_user(username, email, password, role, interests=None) -> int:
    pw_hash, salt = hash_password(password)
    interests = ",".join(i for i in (interests or []) if i in CATEGORIES)
    try:
        with db() as conn:
            cur = conn.execute(
                "INSERT INTO users(username,email,password_hash,salt,role,interests,created_at)"
                " VALUES (?,?,?,?,?,?,?)",
                (username.strip(), email.strip().lower(), pw_hash, salt, role, interests, now_str()))
            return cur.lastrowid
    except sqlite3.IntegrityError:
        raise ValueError("That username or email is already registered.")


def register_user(username, email, password, confirm, role, interests=None) -> tuple[bool, str]:
    errors = validate_registration(username, email, password, confirm, role)
    if errors:
        return False, "\n".join(f"- {e}" for e in errors)
    try:
        create_user(username, email, password, role, interests)
    except ValueError as exc:
        return False, str(exc)
    return True, "Account created! You can now log in."


def authenticate(identifier: str, password: str) -> tuple[dict | None, str]:
    identifier = (identifier or "").strip()
    if not identifier or not password:
        return None, "Enter your username/email and password."
    user = query_one("SELECT * FROM users WHERE username = ? OR email = ?",
                     (identifier, identifier.lower()))
    if user is None:
        hash_password(password)  # keep timing similar
        return None, "Invalid credentials."
    if not verify_password(password, user["password_hash"], user["salt"]):
        return None, "Invalid credentials."
    if not user["is_active"]:
        return None, "This account has been deactivated. Contact the administrator."
    return public_user(user), "ok"


def public_user(row: dict) -> dict:
    return {k: row[k] for k in ("id", "username", "email", "role", "interests")}


def get_user(user_id: int):
    return query_one("SELECT id,username,email,role,interests,is_active FROM users WHERE id=?",
                     (user_id,))


def update_interests(user_id: int, interests: list[str]) -> None:
    with db() as conn:
        conn.execute("UPDATE users SET interests=? WHERE id=?",
                     (",".join(i for i in interests if i in CATEGORIES), user_id))


def set_user_active(user_id: int, active: bool) -> None:
    with db() as conn:
        conn.execute("UPDATE users SET is_active=? WHERE id=? AND role!='admin'",
                     (1 if active else 0, user_id))
