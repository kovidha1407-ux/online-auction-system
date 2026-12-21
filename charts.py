"""Plotly chart builders (consistent palette)."""
import numpy as np
import pandas as pd
import plotly.express as px
import plotly.graph_objects as go

from config import CURRENCY

PALETTE = ["#1E3A8A", "#2563EB", "#38BDF8", "#F59E0B", "#10B981", "#8B5CF6", "#EF4444"]
LAYOUT = dict(template="plotly_white", colorway=PALETTE, margin=dict(l=10, r=10, t=50, b=10),
              font=dict(family="Inter, sans-serif"), title_font_size=16)


def _style(fig, height=340):
    fig.update_layout(height=height, **LAYOUT)
    return fig


def empty_fig(msg="No data yet"):
    fig = go.Figure()
    fig.add_annotation(text=msg, showarrow=False, font=dict(size=16, color="#64748B"))
    fig.update_xaxes(visible=False)
    fig.update_yaxes(visible=False)
    return _style(fig, 260)


def bid_timeline(hist: pd.DataFrame, title="Bid history"):
    if hist.empty:
        return empty_fig("No bids yet")
    fig = px.line(hist, x="created_at", y="amount", markers=True, title=title,
                  labels={"created_at": "Time", "amount": f"Bid ({CURRENCY})"})
    fig.update_traces(line_shape="hv", line_color=PALETTE[1])
    return _style(fig, 300)


def category_price_bar(hist):
    d = hist.groupby("category", as_index=False)["final_price"].mean().sort_values("final_price")
    fig = px.bar(d, x="final_price", y="category", orientation="h", title="Average final price by category",
                 labels={"final_price": f"Avg final price ({CURRENCY})", "category": ""})
    return _style(fig)


def start_vs_final(hist):
    d = hist.sample(min(len(hist), 600), random_state=1)
    fig = px.scatter(d, x="starting_price", y="final_price", color="category", opacity=0.65,
                     title="Starting price vs final price", log_x=True, log_y=True,
                     labels={"starting_price": "Starting price", "final_price": "Final price"})
    lo, hi = d["starting_price"].min(), d["final_price"].max()
    fig.add_trace(go.Scatter(x=[lo, hi], y=[lo, hi], mode="lines", name="No markup",
                             line=dict(dash="dot", color="#94A3B8")))
    return _style(fig, 380)


def markup_box(hist):
    fig = px.box(hist, x="category", y="markup_pct", color="category",
                 title="Price markup over starting price (%)",
                 labels={"markup_pct": "Markup %", "category": ""})
    fig.update_layout(showlegend=False)
    return _style(fig)


def bids_vs_price(hist):
    fig = px.scatter(hist, x="total_bids", y="markup_pct", color="category", opacity=0.6,
                     title="More bids -> higher markup", labels={"total_bids": "Total bids", "markup_pct": "Markup %"})
    return _style(fig)


def feature_importance(imp):
    d = imp.sort_values("importance")
    fig = px.bar(d, x="importance", y="feature", orientation="h", title="What drives the price prediction")
    return _style(fig, 320)


def bids_per_day(bids):
    if bids.empty:
        return empty_fig()
    d = bids.assign(day=pd.to_datetime(bids["created_at"]).dt.date).groupby("day").size().reset_index(name="bids")
    fig = px.area(d, x="day", y="bids", title="Bids per day", markers=True)
    return _style(fig, 300)


def bids_by_hour(bids):
    if bids.empty:
        return empty_fig()
    d = pd.to_datetime(bids["created_at"]).dt.hour.value_counts().reindex(range(24), fill_value=0)
    fig = px.bar(x=d.index, y=d.values, title="Bidding activity by hour of day",
                 labels={"x": "Hour", "y": "Bids"})
    return _style(fig, 300)


def status_pie(products):
    d = products["status"].value_counts().reset_index()
    d.columns = ["status", "count"]
    fig = px.pie(d, names="status", values="count", hole=0.5, title="Auctions by status")
    return _style(fig, 300)


def sales_by_category(winners):
    if winners.empty:
        return empty_fig("No sales yet")
    d = winners.groupby("category", as_index=False)["winning_amount"].sum()
    fig = px.bar(d, x="category", y="winning_amount", title="Sales value by category",
                 labels={"winning_amount": f"Sales ({CURRENCY})", "category": ""})
    return _style(fig, 300)


def top_bar(df, x, y, title, horizontal=True):
    if df.empty:
        return empty_fig()
    fig = px.bar(df, x=y if horizontal else x, y=x if horizontal else y,
                 orientation="h" if horizontal else "v", title=title)
    return _style(fig, 300)


def risk_bar(fraud):
    d = fraud.groupby("bidder", as_index=False)["risk_score"].max().sort_values("risk_score").tail(12)
    fig = px.bar(d, x="risk_score", y="bidder", orientation="h", title="Highest risk score per bidder",
                 color="risk_score", color_continuous_scale=["#10B981", "#F59E0B", "#EF4444"],
                 range_color=[0, 100])
    fig.update_layout(coloraxis_showscale=False)
    return _style(fig, 340)
