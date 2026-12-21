"""Machine-learning features (scikit-learn only, no external APIs).

1. Final-price prediction  - RandomForestRegressor on auction snapshots
2. Recommendations         - TF-IDF content-based filtering + popularity
3. Suspicious bidding      - IsolationForest + transparent rule checks
4. Historical analysis     - combined summary of past + live closed auctions
"""
from datetime import datetime

import numpy as np
import pandas as pd
import streamlit as st
from sklearn.compose import ColumnTransformer
from sklearn.ensemble import IsolationForest, RandomForestRegressor
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.metrics import mean_absolute_error, r2_score
from sklearn.metrics.pairwise import cosine_similarity
from sklearn.model_selection import GroupShuffleSplit
from sklearn.pipeline import Pipeline
from sklearn.preprocessing import OneHotEncoder, StandardScaler

from auction import PRODUCT_SQL
from config import HISTORY_CSV
from database import query_df, query_one
from utils import money, parse_dt

CAT_COLS = ["category", "item_condition"]
HIST_COLS = ["auction_id", "category", "item_condition", "starting_price", "duration_hours",
             "progress", "bids_so_far", "bidders_so_far", "current_price", "final_price"]
REAL_WEIGHT = 5.0   # live-system auctions count 5x more than synthetic history


# ============================================================ price prediction
def _load_history() -> pd.DataFrame:
    if not HISTORY_CSV.exists():
        from seed import ensure_datasets
        ensure_datasets()
    return pd.read_csv(HISTORY_CSV)


def _real_snapshots() -> pd.DataFrame:
    """Turn closed auctions in the DB into training snapshots at 25/50/75/100% of their run."""
    prods = query_df(PRODUCT_SQL + " WHERE p.status='closed' AND COALESCE(b.cnt,0) > 0")
    if prods.empty:
        return pd.DataFrame(columns=HIST_COLS)
    bids = query_df("SELECT product_id, bidder_id, amount, created_at FROM bids")
    bids["ts"] = pd.to_datetime(bids["created_at"])
    rows = []
    for _, p in prods.iterrows():
        b = bids[bids["product_id"] == p["id"]]
        start, end = pd.Timestamp(p["start_time"]), pd.Timestamp(p["end_time"])
        dur = (end - start).total_seconds() / 3600
        if dur <= 0 or b.empty:
            continue
        final = b["amount"].max()
        for frac in (0.25, 0.5, 0.75, 1.0):
            sub = b[b["ts"] <= start + (end - start) * frac]
            rows.append(dict(
                auction_id=f"db_{p['id']}", category=p["category"], item_condition=p["item_condition"],
                starting_price=p["starting_price"], duration_hours=dur, progress=frac,
                bids_so_far=len(sub), bidders_so_far=sub["bidder_id"].nunique(),
                current_price=sub["amount"].max() if len(sub) else p["starting_price"],
                final_price=final))
    return pd.DataFrame(rows, columns=HIST_COLS)


def _features(df: pd.DataFrame) -> pd.DataFrame:
    start = df["starting_price"].astype(float).values
    return pd.DataFrame({
        "category": df["category"].values,
        "item_condition": df["item_condition"].values,
        "log_start": np.log(start),
        "duration_hours": df["duration_hours"].astype(float).values,
        "progress": df["progress"].astype(float).values,
        "bids_so_far": df["bids_so_far"].astype(float).values,
        "bidders_so_far": df["bidders_so_far"].astype(float).values,
        "current_ratio": df["current_price"].astype(float).values / start,
    })


def _pipeline() -> Pipeline:
    pre = ColumnTransformer([("cat", OneHotEncoder(handle_unknown="ignore"), CAT_COLS)],
                            remainder="passthrough", sparse_threshold=0)
    rf = RandomForestRegressor(n_estimators=150, min_samples_leaf=3, random_state=42, n_jobs=-1)
    return Pipeline([("pre", pre), ("rf", rf)])


@st.cache_resource(show_spinner="Training price-prediction model...")
def _train(token: int) -> dict:
    hist = _load_history()[HIST_COLS].assign(real=0)
    real = _real_snapshots().assign(real=1)
    data = pd.concat([hist, real], ignore_index=True)
    X = _features(data)
    y = (data["final_price"] / data["starting_price"]).values
    w = np.where(data["real"] == 1, REAL_WEIGHT, 1.0)

    tr, te = next(GroupShuffleSplit(n_splits=1, test_size=0.2, random_state=42)
                  .split(X, y, groups=data["auction_id"]))
    probe = _pipeline().fit(X.iloc[tr], y[tr], rf__sample_weight=w[tr])
    pred = probe.predict(X.iloc[te]) * data["starting_price"].values[te]
    actual = data["final_price"].values[te]
    early = data["progress"].values[te] <= 0.25
    metrics = {
        "mae": mean_absolute_error(actual, pred), "r2": r2_score(actual, pred),
        "baseline_mae": mean_absolute_error(actual, data["current_price"].values[te]),
        "early_mae": mean_absolute_error(actual[early], pred[early]),
        "early_baseline_mae": mean_absolute_error(actual[early], data["current_price"].values[te][early]),
        "n_rows": len(data), "n_auctions": data["auction_id"].nunique(),
        "n_real": int(real["auction_id"].nunique()) if len(real) else 0,
    }
    model = _pipeline().fit(X, y, rf__sample_weight=w)
    names = model.named_steps["pre"].get_feature_names_out()
    imp = pd.Series(model.named_steps["rf"].feature_importances_, index=names)
    grouped = {}
    for n, v in imp.items():
        key = ("category" if n.startswith("cat__category") else
               "item_condition" if n.startswith("cat__item_condition") else n.split("__", 1)[1])
        grouped[key] = grouped.get(key, 0) + v
    importance = pd.DataFrame({"feature": list(grouped), "importance": list(grouped.values())}) \
        .sort_values("importance", ascending=False)
    return {"model": model, "metrics": metrics, "importance": importance}


def get_price_model() -> dict:
    closed = query_one("SELECT COUNT(*) AS c FROM products WHERE status='closed'")["c"]
    return _train(int(closed))


def predict_final_price(category, condition, starting_price, duration_hours, progress=0.0,
                        bids_so_far=0, bidders_so_far=0, current_price=None) -> dict:
    """Returns the expected final price plus a 10-90 percentile range (tree spread)."""
    bundle = get_price_model()
    current = float(current_price if current_price else starting_price)
    row = pd.DataFrame([dict(category=category, item_condition=condition,
                             starting_price=float(starting_price), duration_hours=float(duration_hours),
                             progress=float(progress), bids_so_far=bids_so_far,
                             bidders_so_far=bidders_so_far, current_price=current)])
    model = bundle["model"]
    Xt = model.named_steps["pre"].transform(_features(row))
    ratios = np.array([t.predict(Xt)[0] for t in model.named_steps["rf"].estimators_])
    pred, low, high = (np.mean(ratios), np.percentile(ratios, 10), np.percentile(ratios, 90))
    s = float(starting_price)
    pred, low, high = max(pred * s, current), max(low * s, current), max(high * s, current)
    return {"predicted": round(float(pred), 2), "low": round(float(low), 2),
            "high": round(float(max(high, pred)), 2)}


def predict_for_product(p: dict) -> dict:
    start, end = parse_dt(p["start_time"]), parse_dt(p["end_time"])
    total = (end - start).total_seconds()
    progress = float(np.clip((datetime.now() - start).total_seconds() / total, 0, 1)) if total > 0 else 0
    return predict_final_price(p["category"], p["item_condition"], p["starting_price"], total / 3600,
                               progress, int(p["bid_count"]), int(p["bidders"]), p["current_price"])


# ============================================================== recommendations
def _doc(df: pd.DataFrame) -> pd.Series:
    return (df["title"] + " " + df["category"] + " " + df["category"] + " "
            + df["item_condition"] + " " + df["description"]).str.lower()


def recommend_products(user_id: int, n: int = 6) -> pd.DataFrame:
    """Content-based recommendations from bid history + declared interests."""
    allp = query_df(PRODUCT_SQL)
    cand = allp[(allp["status"] == "active") & (allp["seller_id"] != user_id)].copy()
    mine = query_df("SELECT product_id, COUNT(*) AS n FROM bids WHERE bidder_id=? GROUP BY product_id",
                    (user_id,))
    cand = cand[~cand["id"].isin(mine["product_id"])]
    if cand.empty:
        return cand.assign(match_pct=[], reason=[])
    vec = TfidfVectorizer(stop_words="english", ngram_range=(1, 2)).fit(_doc(allp))
    C = vec.transform(_doc(cand))
    row = query_one("SELECT interests FROM users WHERE id=?", (user_id,))
    interests = [i for i in (row["interests"] if row else "").split(",") if i]

    profile = None
    bid_prods = allp[allp["id"].isin(mine["product_id"])]
    B = None
    if not bid_prods.empty:
        B = vec.transform(_doc(bid_prods))
        weights = 1 + np.log(mine.set_index("product_id").loc[bid_prods["id"], "n"].values)
        profile = np.asarray(B.multiply(weights[:, None]).sum(axis=0))
    if interests:
        iv = np.asarray(vec.transform([" ".join([i.lower()] * 3) for i in interests]).sum(axis=0))
        profile = iv if profile is None else profile + iv
    pop = cand["bid_count"] / max(cand["bid_count"].max(), 1)
    if profile is None or not np.any(profile):
        cand["score"] = pop
        cand["reason"] = "Trending - popular right now"
    else:
        sim = cosine_similarity(profile, C).ravel()
        cand["score"] = 0.85 * sim + 0.15 * pop.values
        reasons = []
        sim_to_bids = cosine_similarity(C, B) if B is not None else None
        for i, (_, r) in enumerate(cand.iterrows()):
            if sim_to_bids is not None and sim_to_bids[i].max() > 0.08:
                reasons.append(f"Similar to \u201c{bid_prods.iloc[int(sim_to_bids[i].argmax())]['title']}\u201d you bid on")
            elif r["category"] in interests:
                reasons.append(f"Matches your interest in {r['category']}")
            else:
                reasons.append("Popular with other bidders")
        cand["reason"] = reasons
    top = cand.sort_values("score", ascending=False).head(n).copy()
    mx = top["score"].max()
    top["match_pct"] = (100 * top["score"] / mx).round().astype(int) if mx > 0 else 0
    return top


# ============================================================ fraud detection
FRAUD_COLS = ["bidder", "bidder_id", "product_id", "title", "seller", "n_bids", "quick_bids",
              "bid_share", "seller_affinity", "max_jump", "risk_score", "risk_level", "reasons"]


def detect_suspicious_bidding() -> pd.DataFrame:
    """Score every (bidder, auction) pair. Combines explainable rules with an IsolationForest."""
    bids = query_df(
        "SELECT b.id, b.product_id, b.bidder_id, u.username AS bidder, b.amount, b.created_at, "
        "p.seller_id, s.username AS seller, p.title, p.start_time, p.end_time "
        "FROM bids b JOIN users u ON u.id=b.bidder_id JOIN products p ON p.id=b.product_id "
        "JOIN users s ON s.id=p.seller_id ORDER BY b.product_id, b.created_at, b.id")
    if bids.empty:
        return pd.DataFrame(columns=FRAUD_COLS)
    bids["ts"] = pd.to_datetime(bids["created_at"])
    g = bids.groupby("product_id")
    bids["gap"] = g["ts"].diff().dt.total_seconds()
    bids["prev_amt"] = g["amount"].shift(1)
    bids["jump"] = (bids["amount"] / bids["prev_amt"]).fillna(1.0)
    start, end = pd.to_datetime(bids["start_time"]), pd.to_datetime(bids["end_time"])
    bids["pos"] = ((bids["ts"] - start) / (end - start)).clip(0, 1)
    bids["late"] = (bids["pos"] >= 0.95).astype(int)
    bids["quick"] = (bids["gap"] <= 180).astype(int)
    totals = bids.groupby("product_id")["id"].count().rename("total_bids")
    bidder_total = bids.groupby("bidder_id")["id"].count().rename("bidder_total")
    pair_seller = bids.groupby(["bidder_id", "seller_id"])["id"].count().rename("to_seller")
    wins = query_df("SELECT user_id AS bidder_id, COUNT(*) AS wins FROM winners GROUP BY user_id") \
        .set_index("bidder_id")["wins"]

    f = (bids.groupby(["bidder_id", "bidder", "product_id", "title", "seller_id", "seller"])
         .agg(n_bids=("id", "count"), quick_bids=("quick", "sum"), late_bids=("late", "sum"),
              max_jump=("jump", "max")).reset_index())
    f = f.join(totals, on="product_id").join(bidder_total, on="bidder_id")
    f = f.join(pair_seller, on=["bidder_id", "seller_id"])
    f["wins"] = f["bidder_id"].map(wins).fillna(0)
    f["bid_share"] = f["n_bids"] / f["total_bids"]
    f["seller_affinity"] = f["to_seller"] / f["bidder_total"]
    f["late_frac"] = f["late_bids"] / f["n_bids"]

    cols = ["n_bids", "quick_bids", "bid_share", "seller_affinity", "late_frac", "max_jump"]
    anomaly = np.zeros(len(f))
    if len(f) >= 15:
        Xs = StandardScaler().fit_transform(f[cols].astype(float))
        iso = IsolationForest(n_estimators=150, contamination=0.08, random_state=42).fit(Xs)
        raw = -iso.score_samples(Xs)
        anomaly = (raw - raw.min()) / (raw.max() - raw.min() + 1e-9)

    scores, reasons = [], []
    for (_, r), a in zip(f.iterrows(), anomaly):
        s, why = 0.0, []
        if r["quick_bids"] >= 3:
            s += 25
            why.append(f"{int(r['quick_bids'])} bids placed within 3 minutes of the previous bid")
        if r["bid_share"] >= 0.5 and r["n_bids"] >= 3:
            s += 20
            why.append(f"placed {r['bid_share']:.0%} of all bids on this item")
        if r["seller_affinity"] >= 0.75 and r["bidder_total"] >= 8 and r["wins"] == 0:
            s += 30
            why.append(f"{r['seller_affinity']:.0%} of this user's bids go to one seller and they never win")
        if r["late_frac"] >= 0.5 and r["n_bids"] >= 2:
            s += 10
            why.append("most bids in the last 5% of the auction (sniping)")
        if r["max_jump"] >= 3:
            s += 10
            why.append(f"sudden jump to {r['max_jump']:.1f}x the previous bid")
        s += 30 * a
        if a >= 0.75:
            why.append("statistical outlier vs. normal bidding (IsolationForest)")
        scores.append(min(100.0, round(s, 1)))
        reasons.append("; ".join(why) if why else "No unusual behaviour")
    f["risk_score"], f["reasons"] = scores, reasons
    f["risk_level"] = pd.cut(f["risk_score"], [-1, 29.99, 54.99, 101], labels=["Low", "Medium", "High"]).astype(str)
    return f[FRAUD_COLS].sort_values("risk_score", ascending=False).reset_index(drop=True)


# ============================================================ historical analysis
def historical_summary() -> pd.DataFrame:
    """One row per finished auction: synthetic history + closed auctions from the live DB."""
    hist = _load_history().drop_duplicates("auction_id")
    hist = hist[["category", "item_condition", "starting_price", "final_price", "duration_hours",
                 "total_bids", "total_bidders"]].assign(source="Historical dataset")
    live = query_df(
        "SELECT p.category, p.item_condition, p.starting_price, w.winning_amount AS final_price, "
        "p.start_time, p.end_time, COALESCE(b.cnt,0) AS total_bids, COALESCE(b.bidders,0) AS total_bidders "
        "FROM winners w JOIN products p ON p.id=w.product_id "
        "LEFT JOIN (SELECT product_id, COUNT(*) cnt, COUNT(DISTINCT bidder_id) bidders FROM bids "
        "GROUP BY product_id) b ON b.product_id=p.id")
    if not live.empty:
        live["duration_hours"] = (pd.to_datetime(live["end_time"]) - pd.to_datetime(live["start_time"])
                                  ).dt.total_seconds() / 3600
        live = live.drop(columns=["start_time", "end_time"]).assign(source="Live system")
        hist = pd.concat([hist, live], ignore_index=True)
    hist["markup_pct"] = (hist["final_price"] / hist["starting_price"] - 1) * 100
    return hist
