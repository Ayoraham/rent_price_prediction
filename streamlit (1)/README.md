# Lagos Rent Price Predictor -- Demo App

Predicts annual rent for a residential property in Lagos, Nigeria, using
a model trained on ~9,000 real listings scraped from
nigeriapropertycentre.com.

## Run it

```
pip install -r requirements.txt
streamlit run app.py
```

Then open the local URL Streamlit prints (usually http://localhost:8501).

## What's in this folder

- `app.py` -- the Streamlit demo
- `data/xgb_model.json` -- trained XGBoost model
- `data/area_encoding_map.json` -- location price-tier encoding, needed
  to featurize new inputs the same way training data was featurized
- `data/train_features.csv` -- used only to look up valid dropdown
  categories (areas, property types) the model was trained on
- `01_data_cleaning.ipynb` through `05_error_analysis.ipynb` -- the full
  data pipeline and modeling process behind this app

## Model performance

XGBoost, R^2 0.83 / MAPE ~37% on held-out test data (see
`04_modeling.ipynb` and `05_error_analysis.ipynb` for full detail,
including known limitations around sparse areas and room-only listings).
