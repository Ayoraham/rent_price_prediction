"""
Lagos Rent Price Predictor -- interactive demo.

Loads the trained XGBoost model and area encoding map, replicates the
exact same feature engineering used in 03_feature_engineering.ipynb, and
lets someone enter a property's details to get a predicted annual rent.

Run with: streamlit run app.py
"""

import json
import numpy as np
import pandas as pd
import streamlit as st
import xgboost as xgb

st.set_page_config(page_title="Lagos Rent Predictor", page_icon="🏠", layout="centered")

# ---------- Load model + encoding map (cached so it only loads once) ----------

@st.cache_resource
def load_model():
    model = xgb.XGBRegressor()
    model.load_model("../data/xgb_model.json")
    return model

@st.cache_resource
def load_area_map():
    with open("../data/area_encoding_map.json") as f:
        return json.load(f)

@st.cache_resource
def load_train_reference():
    # used only to get the exact category lists the model was trained on,
    # so dropdowns can't produce a category XGBoost has never seen
    return pd.read_csv("../data/train_features.csv")

model = load_model()
area_map = load_area_map()
train_ref = load_train_reference()
global_mean_log_price = train_ref["log_price"].mean()

AREAS = sorted(area_map.keys())
PROPERTY_TYPES = sorted(train_ref["property_type"].unique().tolist())
PROPERTY_SUBTYPES = sorted(train_ref["property_subtype"].unique().tolist())

# Human-readable labels for the raw slug-style values
def humanize(slug: str) -> str:
    return slug.replace("-", " ").title()

AREA_LABELS = {a: humanize(a) for a in AREAS}
TYPE_LABELS = {t: humanize(t) for t in PROPERTY_TYPES}
SUBTYPE_LABELS = {s: ("Not specified" if s == "unspecified" else humanize(s)) for s in PROPERTY_SUBTYPES}

# ---------- Header ----------

st.title("🏠 Lagos Rent Price Predictor")
st.caption(
    "Estimates annual rent for a residential property in Lagos, trained on "
    "~9,000 real listings scraped from nigeriapropertycentre.com (Aug 2026)."
)

st.divider()

# ---------- Input form ----------

col1, col2 = st.columns(2)

with col1:
    area = st.selectbox(
        "Area",
        options=AREAS,
        format_func=lambda a: AREA_LABELS[a],
        index=AREAS.index("lekki") if "lekki" in AREAS else 0,
        help="The Lagos neighbourhood the property is in.",
    )
    property_type = st.selectbox(
        "Property type",
        options=PROPERTY_TYPES,
        format_func=lambda t: TYPE_LABELS[t],
    )
    property_subtype = st.selectbox(
        "Property subtype",
        options=PROPERTY_SUBTYPES,
        format_func=lambda s: SUBTYPE_LABELS[s],
        help="Leave as 'Not specified' if unsure -- about half of real listings don't state one either.",
    )

with col2:
    bedrooms = st.number_input("Bedrooms", min_value=0, max_value=10, value=3, step=1)
    bathrooms = st.number_input("Bathrooms", min_value=0, max_value=10, value=3, step=1)
    toilets = st.number_input("Toilets", min_value=0, max_value=10, value=4, step=1)

st.markdown("**Amenities** (check any that apply)")
am1, am2, am3, am4, am5 = st.columns(5)
has_pool = am1.checkbox("Pool")
has_bq = am2.checkbox("BQ")
has_gym = am3.checkbox("Gym")
has_furnished = am4.checkbox("Furnished")
has_serviced = am5.checkbox("Serviced")

has_room_only = st.checkbox(
    "This is a single room / shared apartment, not a whole unit",
    help="The model treats these very differently from whole-unit rentals -- check this if you're pricing a room within a shared apartment.",
)

st.divider()

# ---------- Predict ----------

if st.button("Predict rent", type="primary", use_container_width=True):
    total_rooms = bedrooms + bathrooms + toilets
    area_target_enc = area_map.get(area, global_mean_log_price)

    input_row = pd.DataFrame([{
        "bedrooms": bedrooms,
        "bathrooms": bathrooms,
        "toilets": toilets,
        "total_rooms": total_rooms,
        "area_target_enc": area_target_enc,
        "has_pool": int(has_pool),
        "has_bq": int(has_bq),
        "has_gym": int(has_gym),
        "has_furnished": int(has_furnished),
        "has_serviced": int(has_serviced),
        "has_room_only": int(has_room_only),
        "property_type": property_type,
        "property_subtype": property_subtype,
        "area": area,
    }])

    cat_cols = ["property_type", "property_subtype", "area"]
    for col in cat_cols:
        train_categories = train_ref[col].astype("category").cat.categories
        input_row[col] = pd.Categorical(input_row[col], categories=train_categories)

    pred_log = model.predict(input_row)[0]
    pred_price = np.expm1(pred_log)

    # Rough uncertainty band using the model's known overall MAPE (~37%),
    # not a per-prediction confidence interval -- flagged as such in the UI
    mape = 0.37
    low = pred_price * (1 - mape)
    high = pred_price * (1 + mape)

    st.success("### Estimated annual rent")
    st.markdown(f"## ₦{pred_price:,.0f} / year")
    st.caption(
        f"Typical range: ₦{low:,.0f} – ₦{high:,.0f} "
        "(based on the model's overall ~37% average error, not a per-listing confidence interval)"
    )

    if has_room_only:
        st.warning(
            "Room-only listings are harder for this model to price accurately -- "
            "in testing, predictions for this category were off by 84% on average, "
            "well above the ~37% typical error for whole-unit listings. Treat this "
            "estimate as a rough guide only."
        )

    area_count = int((train_ref["area"] == area).sum())
    if area_count < 30:
        st.info(
            f"Only {area_count} training listings exist for {AREA_LABELS[area]} -- "
            "predictions for less-represented areas are less reliable than for "
            "high-volume areas like Lekki or Ikoyi."
        )

st.divider()
st.caption(
    "Model: XGBoost, R² 0.83 / MAPE 37% on held-out test data. "
    "Trained on residential rent listings only (no commercial/land). "
    "Built as a portfolio project -- not a substitute for professional valuation."
)
