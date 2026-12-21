"""Streamlit styling and reusable UI helpers."""
import hashlib
import textwrap

import streamlit as st
from PIL import Image, ImageDraw, ImageFont

from config import BASE_DIR, PLACEHOLDER_DIR
from utils import esc, money, time_left_text

CATEGORY_COLORS = {
    "Electronics": ("#1E3A8A", "#38BDF8"), "Fashion": ("#9D174D", "#F9A8D4"),
    "Art & Collectibles": ("#92400E", "#FCD34D"), "Home & Furniture": ("#065F46", "#6EE7B7"),
    "Sports": ("#9A3412", "#FDBA74"), "Books": ("#5B21B6", "#C4B5FD"), "Jewelry": ("#854D0E", "#FDE68A"),
}
STATUS_LABEL = {"active": ("LIVE", "live"), "scheduled": ("UPCOMING", "scheduled"),
                "closed": ("ENDED", "closed"), "cancelled": ("CANCELLED", "closed")}

CSS = """
<style>
.block-container{padding-top:2rem;max-width:1250px}
[data-testid="stSidebar"]{background:linear-gradient(180deg,#0F1F4B 0%,#1E3A8A 100%)}
[data-testid="stSidebar"] *{color:#E8EEFF}
[data-testid="stSidebar"] [data-testid="stSidebarNav"] a[aria-current="page"]{background:rgba(255,255,255,.16);border-radius:10px}
[data-testid="stSidebar"] .stButton>button{background:rgba(255,255,255,.12);border:1px solid rgba(255,255,255,.3);color:#fff}
.hero{background:linear-gradient(135deg,#1E3A8A 0%,#2563EB 60%,#38BDF8 100%);color:#fff;
      padding:2.2rem 2.4rem;border-radius:20px;margin-bottom:1.2rem;box-shadow:0 8px 24px rgba(37,99,235,.25)}
.hero h1{color:#fff;margin:0 0 .4rem 0;font-size:2.2rem}
.hero p{color:#E0ECFF;font-size:1.05rem;margin:0}
.badge{display:inline-block;padding:2px 10px;border-radius:999px;font-size:.72rem;font-weight:700;
       background:#E0E7FF;color:#1E3A8A;margin:0 6px 4px 0;letter-spacing:.03em}
.badge.live{background:#DCFCE7;color:#166534}.badge.closed{background:#FEE2E2;color:#991B1B}
.badge.scheduled{background:#FEF3C7;color:#92400E}.badge.cond{background:#F1F5F9;color:#334155}
.card-title{font-weight:700;font-size:1.02rem;line-height:1.3;margin:.5rem 0 .3rem 0;color:#0F172A;
            min-height:2.6em;display:-webkit-box;-webkit-line-clamp:2;-webkit-box-orient:vertical;overflow:hidden}
.price{font-size:1.4rem;font-weight:800;color:#1E3A8A;margin:.2rem 0}
.muted{color:#64748B;font-size:.85rem;margin-bottom:.4rem}
div[data-testid="stMetric"]{background:#fff;border:1px solid #E2E8F0;padding:14px 16px;border-radius:14px;
                            box-shadow:0 1px 3px rgba(15,23,42,.06)}
div[data-testid="stVerticalBlockBorderWrapper"]{border-radius:16px}
.stButton>button[kind="primary"]{background:#2563EB;border:none;font-weight:600}
.user-chip{background:rgba(255,255,255,.12);border-radius:12px;padding:.7rem .9rem;margin-bottom:.6rem}
.ai-box{background:linear-gradient(135deg,#EEF2FF,#E0F2FE);border:1px solid #C7D2FE;border-radius:14px;padding:.9rem 1.1rem}
.win-box{background:#ECFDF5;border:1px solid #A7F3D0;border-radius:14px;padding:.9rem 1.1rem}
</style>
"""


def inject_css():
    st.markdown(CSS, unsafe_allow_html=True)


def current_user():
    return st.session_state.get("user")


def require_role(*roles):
    user = current_user()
    if not user or user["role"] not in roles:
        st.error("You do not have access to this page.")
        st.stop()
    return user


def flash(kind: str, msg: str):
    st.session_state["_flash"] = (kind, msg)


def show_flash():
    item = st.session_state.pop("_flash", None)
    if item:
        getattr(st, item[0])(item[1])


def badge(text, cls=""):
    return f"<span class='badge {cls}'>{esc(text)}</span>"


def status_badge(status):
    label, cls = STATUS_LABEL.get(status, (status.upper(), ""))
    return badge(label, cls)


# --------------------------------------------------------------- images
def _font(size):
    for name in ("DejaVuSans-Bold.ttf", "arialbd.ttf", "Arial Bold.ttf", "Helvetica.ttc"):
        try:
            return ImageFont.truetype(name, size)
        except OSError:
            continue
    try:
        return ImageFont.load_default(size=size)
    except TypeError:
        return ImageFont.load_default()


def _make_placeholder(title, category, out):
    c1, c2 = CATEGORY_COLORS.get(category, ("#334155", "#94A3B8"))
    w, h = 640, 480
    img = Image.new("RGB", (w, h), c1)
    top = tuple(int(c1[i:i + 2], 16) for i in (1, 3, 5))
    bot = tuple(int(c2[i:i + 2], 16) for i in (1, 3, 5))
    d = ImageDraw.Draw(img)
    for y in range(h):
        t = y / h
        d.line([(0, y), (w, y)], fill=tuple(int(top[k] + (bot[k] - top[k]) * t) for k in range(3)))
    d.ellipse([w - 220, -80, w + 60, 200], fill=None, outline=(255, 255, 255), width=3)
    d.ellipse([-60, h - 180, 160, h + 40], fill=None, outline=(255, 255, 255), width=3)
    f_big, f_small = _font(38), _font(22)
    lines = textwrap.wrap(title, 20)[:4]
    y = h // 2 - len(lines) * 26
    for line in lines:
        tw = d.textlength(line, font=f_big)
        d.text(((w - tw) / 2, y), line, font=f_big, fill="white")
        y += 52
    tw = d.textlength(category.upper(), font=f_small)
    d.text(((w - tw) / 2, h - 60), category.upper(), font=f_small, fill=(255, 255, 255))
    img.save(out, "PNG")


def get_image(p) -> str:
    path = p.get("image_path")
    if isinstance(path, str) and path and (BASE_DIR / path).exists():
        return str(BASE_DIR / path)
    key = hashlib.md5(f"{p['title']}|{p['category']}".encode()).hexdigest()[:12]
    out = PLACEHOLDER_DIR / f"{key}.png"
    if not out.exists():
        _make_placeholder(p["title"], p["category"], out)
    return str(out)


# ---------------------------------------------------------------- cards
def product_card(p, state_key: str, key: str, label="View & Bid", extra: str | None = None):
    with st.container(border=True):
        st.image(get_image(p))
        price_label = "Current bid" if p["bid_count"] else "Starting bid"
        when = (f"⏳ {time_left_text(p['end_time'])}" if p["status"] == "active"
                else "Starts soon" if p["status"] == "scheduled" else "Auction ended")
        st.markdown(
            f"<div class='card-title'>{esc(p['title'])}</div>"
            f"<div>{status_badge(p['status'])}{badge(p['category'])}{badge(p['item_condition'], 'cond')}</div>"
            f"<div class='muted'>{price_label}</div><div class='price'>{money(p['current_price'])}</div>"
            f"<div class='muted'>🔨 {int(p['bid_count'])} bids &nbsp;·&nbsp; {when}</div>",
            unsafe_allow_html=True)
        if extra:
            st.caption(extra)
        if st.button(label, key=f"{key}_{p['id']}", type="primary"):
            st.session_state[state_key] = int(p["id"])
            st.rerun()


def product_grid(df, state_key: str, key: str, cols: int = 3, label="View & Bid", extras=None):
    rows = list(df.to_dict("records"))
    for i in range(0, len(rows), cols):
        columns = st.columns(cols)
        for col, p in zip(columns, rows[i:i + cols]):
            with col:
                product_card(p, state_key, key, label, extras.get(p["id"]) if extras else None)
