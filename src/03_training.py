import pandas as pd
import numpy as np
import pickle
import matplotlib.pyplot as plt
from sklearn.ensemble import RandomForestRegressor
from sklearn.model_selection import TimeSeriesSplit
from sklearn.metrics import mean_absolute_error, r2_score
from solar_konfiguration import SOLAR_SKALIERUNG


DATEI = "daten/verarbeitet/solar_und_wetter_merged_v3.csv"
ZIEL = "leistung_median"
FEATURES_MIT_MONAT = [
    "temp_2m", "is_day", "precipitation(mm)", "wind_speed_10m",
    "cloud_cover_total", "cloud_cover_low", "cloud_cover_mid",
    "cloud_cover_high", "global_tilted_irradiance",
    "diffuse_radiation", "direct_radiation",
    "Stunde", "Monat", "sonnen_azimuth", "sonnen_elevation"
]
FEATURES_OHNE_MONAT = [f for f in FEATURES_MIT_MONAT if f != "Monat"]
FEATURES = FEATURES_OHNE_MONAT

df=pd.read_csv(DATEI)
df["Uhrzeit"] = pd.to_datetime(df["Uhrzeit"], format="mixed")
df["Stunde"] = df["Uhrzeit"].dt.hour
df["Monat"] = df["Uhrzeit"].dt.month

from pvlib import solarposition
zeit_lokal = df["Uhrzeit"].dt.tz_localize("Europe/Zurich", ambiguous="NaT", nonexistent="NaT")
pos = solarposition.get_solarposition(zeit_lokal, latitude=47.14514783161517, longitude=8.42662111072889)
df["sonnen_azimuth"] = pos["azimuth"].values
df["sonnen_elevation"] = pos["elevation"].values


START_DATUM = "2026-01-01"
df = df[df["Uhrzeit"] >= START_DATUM]
df = df[~df["Uhrzeit"].between("2026-08-08", "2026-08-13")]
df = df.dropna(subset=FEATURES + [ZIEL]).reset_index(drop=True)
print(f"Daten ab {START_DATUM}: {len(df):,} Zeilen")


x = df[FEATURES]
y = df[ZIEL]

split = int(len(df) * 0.8)
x_train, x_test = x.iloc[:split], x.iloc[split:]
y_train, y_test = y.iloc[:split], y.iloc[split:]
print(f"Trainingsdaten: {len(x_train):,} Zeilen, Testdaten: {len(x_test):,} Zeilen")
print(f"Testzeitraum: {df['Uhrzeit'].iloc[split]} bis {df['Uhrzeit'].iloc[-1]}")




print("\nL12: Vergleich mit/ohne Monat")
for name, feats in [("mit Monat", FEATURES_MIT_MONAT), ("ohne Monat", FEATURES_OHNE_MONAT)]:
    m_test = RandomForestRegressor(n_estimators=300, random_state=42, n_jobs=-1)
    m_test.fit(df[feats].iloc[:split], y_train)
    p_test = m_test.predict(df[feats].iloc[split:])
    print(f"  {name}: MAE {mean_absolute_error(y_test, p_test):.1f} W, R² {r2_score(y_test, p_test):.3f}")




modell = RandomForestRegressor(n_estimators=300, random_state=42, n_jobs=-1)
modell.fit(x_train, y_train)

prediction = modell.predict(x_test)
mean = mean_absolute_error(y_test, prediction)
r2 = r2_score(y_test, prediction)

print(f"Mean Absolute Error: {mean:.1f} W")
print(f"R² Score: {r2:.3f}")

baseline = np.full(len(y_test), y_train.mean())
baseline_error = mean_absolute_error(y_test, baseline)
print(f"Baseline Mean Absolute Error: {baseline_error:.1f} W")

train_df = df.iloc[:split]
stunden_median = train_df.groupby("Stunde")[ZIEL].median()
baseline_stunde = df.iloc[split:]["Stunde"].map(stunden_median)
print(f"Baseline (Stundenmedian) MAE: {mean_absolute_error(y_test, baseline_stunde):.1f} W")

tscv = TimeSeriesSplit(n_splits=5)
print("\nCross-Validation:")
for i, (train_index, test_index) in enumerate(tscv.split(x)):
    m = RandomForestRegressor(n_estimators=300, random_state=42, n_jobs=-1)
    m.fit(x.iloc[train_index], y.iloc[train_index])
    p = m.predict(x.iloc[test_index])
    print(f"  Testzeitraum: {df['Uhrzeit'].iloc[test_index].min()} bis {df['Uhrzeit'].iloc[test_index].max()}")
    print(f"Fold {i+1}: Mean Absolute Error: {mean_absolute_error(y.iloc[test_index], p):.1f} W, R² Score: {r2_score(y.iloc[test_index], p):.3f}")

wichtig = pd.Series(modell.feature_importances_, index=FEATURES).sort_values()
wichtig.plot(kind="barh", title="Feature Importance")
plt.tight_layout()
plt.savefig("ergebnisse/feature_importance_v3.png", dpi=150)
plt.close()

test_df = df.iloc[split:].copy()
test_df["Predicted"] = prediction

test_df["Fehler"] = (test_df[ZIEL] - test_df["Predicted"]).abs()
print("\nMAE pro Monat:")
print(test_df.groupby("Monat")["Fehler"].mean().round(1))

letzte = test_df.tail(24*31)
plt.figure(figsize=(12, 5))
plt.plot(letzte["Uhrzeit"], letzte[ZIEL], label="Gemessene Leistung")
plt.plot(letzte["Uhrzeit"], letzte["Predicted"], label="Vorhergesagte Leistung")
plt.legend()
plt.title("Vorhersage vs. Messung (letzte 31 Tage)")
plt.tight_layout()
plt.savefig("ergebnisse/vorhersage_vs_messung_v6.png", dpi=150)
plt.close()

with open("modelle/solar_modell.pkl", "wb") as f:
    pickle.dump({"modell": modell, "features": FEATURES, "solar_skalierung": SOLAR_SKALIERUNG}, f)
print("Modell und Features wurden in 'solar_modell.pkl' gespeichert.")