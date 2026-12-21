"""AI / ML insights page (available to every logged-in role)."""
import streamlit as st

import charts
import ml
from config import CATEGORIES, CONDITIONS, CURRENCY
from ui import require_role
from utils import money


def insights_page():
    require_role("buyer", "seller", "admin")
    st.title("🤖 AI Market Insights")
    t1, t2, t3 = st.tabs(["💡 Price predictor", "📚 Historical analysis", "🧠 Model performance"])

    with t1:
        st.write("Estimate the final price of an auction using the trained Random Forest model.")
        a, b, c = st.columns(3)
        cat = a.selectbox("Category", CATEGORIES)
        cond = b.selectbox("Condition", CONDITIONS)
        dur = c.selectbox("Auction length", [24, 48, 72, 96, 120, 168], index=2, format_func=lambda h: f"{h} hours")
        a, b, c = st.columns(3)
        start = a.number_input(f"Starting price ({CURRENCY})", min_value=1.0, value=5000.0, step=500.0)
        progress = b.slider("Auction progress", 0, 100, 0, format="%d%%") / 100
        bids_so_far = c.number_input("Bids so far", min_value=0, value=0, step=1)
        cur = start
        if bids_so_far > 0:
            cur = st.number_input(f"Current highest bid ({CURRENCY})", min_value=float(start), value=float(start) * 1.2,
                                  step=100.0)
        est = ml.predict_final_price(cat, cond, start, dur, progress, int(bids_so_far),
                                     max(1, int(bids_so_far * 0.6)) if bids_so_far else 0, cur)
        m = st.columns(3)
        m[0].metric("Predicted final price", money(est["predicted"]))
        m[1].metric("Low estimate (10th pct)", money(est["low"]))
        m[2].metric("High estimate (90th pct)", money(est["high"]))

    with t2:
        hist = ml.historical_summary()
        st.caption(f"{len(hist)} completed auctions analysed "
                   f"({(hist['source'] == 'Live system').sum()} from this platform, "
                   f"{(hist['source'] == 'Historical dataset').sum()} from the sample historical dataset).")
        k = st.columns(4)
        k[0].metric("Avg final price", money(hist["final_price"].mean()))
        k[1].metric("Avg markup", f"{hist['markup_pct'].mean():.0f}%")
        k[2].metric("Avg bids / auction", f"{hist['total_bids'].mean():.1f}")
        k[3].metric("Avg bidders / auction", f"{hist['total_bidders'].mean():.1f}")
        l, r = st.columns(2)
        l.plotly_chart(charts.category_price_bar(hist), key="h_cat")
        r.plotly_chart(charts.markup_box(hist), key="h_box")
        l, r = st.columns(2)
        l.plotly_chart(charts.start_vs_final(hist), key="h_scatter")
        r.plotly_chart(charts.bids_vs_price(hist), key="h_bids")
        corr = hist[["starting_price", "final_price", "duration_hours", "total_bids", "total_bidders",
                     "markup_pct"]].corr().round(2)
        with st.expander("Correlation matrix"):
            st.dataframe(corr)

    with t3:
        bundle = ml.get_price_model()
        m, imp = bundle["metrics"], bundle["importance"]
        st.write(f"Random Forest trained on **{m['n_rows']:,} snapshots** from **{m['n_auctions']} auctions** "
                 f"({m['n_real']} real auctions from this platform, weighted {ml.REAL_WEIGHT:.0f}x). "
                 "Evaluated on held-out auctions (no auction appears in both train and test).")
        k = st.columns(4)
        k[0].metric("R² (hold-out)", f"{m['r2']:.3f}")
        k[1].metric("MAE overall", money(m["mae"]), delta=f"baseline {money(m['baseline_mae'])}", delta_color="off")
        k[2].metric("MAE early (≤25% elapsed)", money(m["early_mae"]),
                    delta=f"baseline {money(m['early_baseline_mae'])}", delta_color="off")
        k[3].metric("Training rows", f"{m['n_rows']:,}")
        st.caption("Baseline = simply using the current highest bid as the final-price guess. "
                   "The historical dataset is synthetic sample data; accuracy on real auctions improves as "
                   "more auctions finish on the platform.")
        st.plotly_chart(charts.feature_importance(imp), key="imp")
