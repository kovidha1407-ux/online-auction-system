# 🔨 AuctionHub - Online Auction System (Python + Streamlit)

A complete online auction platform with Buyer / Seller / Admin roles, automatic auction start/end,
automatic winner selection and four real machine-learning features. No paid APIs, no API keys.

**Stack:** Streamlit · Python · SQLite · Pandas · Scikit-learn · Plotly

## Folder structure
```
auction_system/
├── app.py                  # entry point: navigation, sessions, auto-sync of auctions
├── config.py               # paths, categories, currency, constants
├── database.py             # SQLite connection, transactions, schema (4 tables)
├── auth.py                 # registration, login, PBKDF2-SHA256 salted password hashing
├── auction.py              # listing, bidding rules, auto start/end, winners, reports queries
├── ml.py                   # price prediction, recommendations, fraud detection, historical analysis
├── charts.py               # Plotly chart builders
├── ui.py                   # CSS theme, product cards, placeholder image generator
├── components.py           # product detail + bid panel
├── seed.py                 # sample datasets + demo data (python seed.py --reset)
├── utils.py                # money / time helpers
├── requirements.txt
├── .streamlit/config.toml  # theme
├── views/
│   ├── public.py           # home, login, register
│   ├── buyer.py            # browse, recommendations, my bids, won auctions
│   ├── seller.py           # dashboard, add product, my products, received bids
│   ├── admin.py            # overview, users, auctions, bidding, fraud, reports
│   └── insights.py         # AI price predictor, historical analysis, model performance
├── data/
│   ├── sample_products.csv        # 27 sample products
│   ├── historical_auctions.csv    # ~5,600 historical auction snapshots (synthetic) for ML
│   └── auction.db                 # created automatically on first run
└── images/                 # uploaded + generated product images (auto-created)
```

## Install & run
```bash
# 1. (recommended) create a virtual environment
python -m venv .venv
source .venv/bin/activate          # Windows: .venv\Scripts\activate

# 2. install dependencies
pip install -r requirements.txt

# 3. run
streamlit run app.py
```
Open http://localhost:8501. On first run the database and demo data are created automatically.
To reset everything: `python seed.py --reset`.

## Demo accounts
| Role | Username | Password |
|---|---|---|
| Admin | `admin` | `Admin@123` |
| Seller | `techhub`, `vintage_vault`, `art_gallery_hub` | `Pass@1234` |
| Buyer | `alice`, `bob`, `charlie`, `diana`, `eric`, `farah` | `Pass@1234` |
| Buyer (planted suspicious pattern) | `bidmaster99`, `dealhunter77` | `Pass@1234` |

## Suggested demo script (≈10 min)
1. **Home** (guest) - live stats, ending-soon items, demo accounts. **Register** a new buyer (note validation).
2. **Seller** (`techhub`): Add Product → pick **"5 minutes (demo)"** duration, upload an image, see the **AI price estimate**.
   Check **Dashboard**, **My Products** (edit/extend/cancel) and **Received Bids**.
3. **Buyer** (`alice`): Browse → search/filter/sort → open the new item → try a bid below the minimum (rejected)
   → place a valid bid. Open **Recommended For You**, **My Bids**.
4. Log in as `bob` in another browser/incognito window and outbid alice; watch the price update on refresh.
5. Wait for the 5-minute auction to end: it closes **automatically** (checked every 10 s), the **winner is selected
   automatically** and appears under *Won Auctions* and in the admin *Reports*.
6. **Admin**: Overview → Manage Users (deactivate/re-activate) → Bidding Activity → **Fraud Detection** (the planted
   `bidmaster99` / `dealhunter77` ping-pong pattern is flagged HIGH with reasons) → Reports (download ZIP/CSV).
7. **AI Insights**: price predictor, historical charts, model accuracy and feature importance.

## How the main features work
**Auction management** - `sync_auctions()` (auction.py) runs on every page load and every 10 s via a background
`st.fragment`; it activates scheduled auctions, closes ended ones and inserts the winner (highest bid, earliest
time wins ties). `place_bid()` runs inside a `BEGIN IMMEDIATE` SQLite transaction so two buyers cannot both win a race.
Bid rules: must beat the highest bid by at least the minimum increment, no bidding on your own item, no consecutive
bids by the same leader, no bids on non-live auctions, absurd (>20×) bids blocked.

**AI / ML (all scikit-learn, trained locally)**
| Feature | Method |
|---|---|
| Final-price prediction | `RandomForestRegressor` on auction snapshots (category, condition, start price, duration, progress, bids, bidders, current price). Predicts final/start ratio; the spread across trees gives the 10-90 % range. Trained on the sample history + real closed auctions (weighted 5×), evaluated on held-out *auctions* (grouped split). |
| Recommendations | Content-based: TF-IDF vectors of titles/descriptions, user profile from bid history + chosen interests, cosine similarity blended with popularity; each card explains *why*. |
| Suspicious bidding | Explainable rules (rapid-fire bids, bid dominance, one-seller affinity with no wins, sniping, price jumps) + `IsolationForest` anomaly score → 0-100 risk score and reasons. |
| Historical analysis | Pandas + Plotly: price by category, markup distribution, start-vs-final scatter, bids-vs-markup, correlations. |

> **Note:** `historical_auctions.csv` is *synthetic sample data* generated by `seed.py` (fixed random seed) so the
> model works on day one. Accuracy numbers shown in the app are on that data; the model retrains automatically as
> real auctions finish on the platform. Prices are in Indian rupees (₹) - change `CURRENCY` in `config.py`.

## Security notes
Passwords: PBKDF2-HMAC-SHA256, 120 000 iterations, per-user 16-byte salt, constant-time comparison.
All SQL is parameterised; user text is HTML-escaped before display; uploads are verified with Pillow, re-encoded
and size-limited; login is rate-limited (5 failures → 60 s lock); admin accounts cannot be self-registered.
