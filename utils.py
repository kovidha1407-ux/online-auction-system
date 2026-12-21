"""Small helpers shared by backend and UI (no Streamlit imports)."""
import html
from datetime import datetime

from config import CURRENCY

DT_FMT = "%Y-%m-%d %H:%M:%S"
esc = html.escape


def now_str() -> str:
    return datetime.now().strftime(DT_FMT)


def parse_dt(value: str) -> datetime:
    return datetime.strptime(value, DT_FMT)


def money(value) -> str:
    try:
        return f"{CURRENCY}{float(value):,.2f}"
    except (TypeError, ValueError):
        return "-"


def time_left_text(end_time: str) -> str:
    secs = int((parse_dt(end_time) - datetime.now()).total_seconds())
    if secs <= 0:
        return "Ended"
    d, r = divmod(secs, 86400)
    h, r = divmod(r, 3600)
    m, s = divmod(r, 60)
    if d:
        return f"{d}d {h}h {m}m"
    if h:
        return f"{h}h {m}m"
    return f"{m}m {s:02d}s"


def mask_name(name: str) -> str:
    name = str(name)
    return name[0] + "*" if len(name) <= 2 else f"{name[0]}***{name[-1]}"
