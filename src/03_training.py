import pandas as pd
import numpy as np
import pickle
import matplotlib.pyplot as plt
from sklearn.ensemble import RandomForestRegressor
from sklearn.metrics import mean_absolute_error, r2_score
from solar_konfiguration import SOLAR_SKALIERUNG
from pvlib import solarposition


DATEI = "daten/verarbeitet/solar_und_wetter_merged_v4.csv"
ZIEL = "leistung_mittel"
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


zeit_lokal = df["Uhrzeit"].dt.tz_localize("Europe/Zurich", ambiguous="NaT", nonexistent="NaT")
pos = solarposition.get_solarposition(zeit_lokal, latitude=47.14514783161517, longitude=8.42662111072889)
df["sonnen_azimuth"] = pos["azimuth"].values
df["sonnen_elevation"] = pos["elevation"].values


START_DATUM = pd.Timestamp("2025-10-01")
MAX_DATUM = pd.Timestamp("2026-10-17")
df["Uhrzeit"] = pd.to_datetime(df["Uhrzeit"], format="mixed")
ende_exklusiv = MAX_DATUM + pd.Timedelta(days=1)
df = df[
    (df["Uhrzeit"] >= START_DATUM)
    & (df["Uhrzeit"] < ende_exklusiv)
].copy()


ausschluss_start = pd.Timestamp("2026-08-11")
ausschluss_ende = pd.Timestamp("2026-08-14")

ausschliessen = (
    (df["Uhrzeit"] >= ausschluss_start)
    & (df["Uhrzeit"] < ausschluss_ende)
)
df = df[~ausschliessen]

df = df.sort_values("Uhrzeit").reset_index(drop=True)
df = df.dropna(subset=FEATURES + [ZIEL]).reset_index(drop=True)
print(f"Daten ab {START_DATUM}: {len(df):,} Zeilen")
print(f"Gesamtzeitraum: {df['Uhrzeit'].min()} bis {df['Uhrzeit'].max()}")

zeit_min = df["Uhrzeit"].min()
zeit_max = df["Uhrzeit"].max()
cutoff = zeit_min + (zeit_max - zeit_min) * 0.8

train_mask = df["Uhrzeit"] < cutoff
test_mask = ~train_mask

split = int(np.flatnonzero(test_mask.to_numpy())[0])

x = df[FEATURES]
y = df[ZIEL]

x_train = x.iloc[:split]
x_test = x.iloc[split:]
y_train = y.iloc[:split]
y_test = y.iloc[split:]

print(f"Trainingsdaten: {len(x_train):,} Zeilen")
print(f"Testdaten: {len(x_test):,} Zeilen")
print(f"Split-Zeitpunkt: {df['Uhrzeit'].iloc[split]}")
print(f"Testzeitraum: {df['Uhrzeit'].iloc[split]} "
    f"bis {df['Uhrzeit'].iloc[-1]}"
)

print("\nL12: Vergleich mit/ohne Monat")

for name, feats in [("mit Monat", FEATURES_MIT_MONAT), ("ohne Monat", FEATURES_OHNE_MONAT)]:
    m_test = RandomForestRegressor(n_estimators=300, random_state=42, n_jobs=-1)
    m_test.fit(df[feats].iloc[:split], y_train)
    p_test = m_test.predict(df[feats].iloc[split:])
    print(f"  {name}: MAE {mean_absolute_error(y_test, p_test):.1f} W, R² {r2_score(y_test, p_test):.3f}")


modell = RandomForestRegressor(n_estimators=300, random_state=42, n_jobs=-1)
modell.fit(x_train, y_train)

prediction = modell.predict(x_test)
mae = mean_absolute_error(y_test, prediction)
print(f"\nMean Absolute Error: {mae:.1f} W")

if len(y_test) >= 2:
    r2 = r2_score(y_test, prediction)
    print(f"R² Score: {r2:.3f}")
else:
    print("R² Score: Nicht berechenbar (zu wenige Testdaten)")

sonne = df.iloc[split:]["sonnen_elevation"].to_numpy() > 0

if sonne.any():
    y_test_tag = y_test.to_numpy()[sonne]
    prediction_tag = prediction[sonne]

    mae_tag = mean_absolute_error(y_test.to_numpy()[sonne], prediction[sonne])
    print(f"Tageslicht-MAE: {mae_tag:.1f} W")

    if len(y_test_tag) >= 2:
        r2_tag = r2_score(y_test.to_numpy()[sonne], prediction[sonne])
        print(f"Tageslicht-R²: {r2_tag:.3f}")
   
    else:
        print("Tageslicht-R²: Nicht berechenbar (zu wenige Testdaten)")


baseline = np.full(len(y_test), y_train.mean())
baseline_error = mean_absolute_error(y_test, baseline)
print(f"Baseline Mean Absolute Error: {baseline_error:.1f} W")

train_df = df.iloc[:split]
test_df = df.iloc[split:].copy()

stunden_median = train_df.groupby("Stunde")[ZIEL].median()
baseline_stunde = test_df["Stunde"].map(stunden_median)

if baseline_stunde.isna().any():
    print(
        "Achtung: Für mindestens eine Test-Stunde fehlt ein "
        "Trainingsmedian."
    )
else:
    print(
        "Baseline (Stundenmedian) MAE: "
        f"{mean_absolute_error(y_test, baseline_stunde):.1f} W"
    )

print("\nTageslicht-Vergleich (nur Stunden mit Sonnenhöhe > 0):")

# Alle Arrays müssen gleich lang sein und in derselben Test-Reihenfolge stehen.
y_test_np = y_test.to_numpy()
baseline_stunde_np = baseline_stunde.to_numpy()

assert len(sonne) == len(y_test_np) == len(prediction) == len(baseline) == len(baseline_stunde_np)

anzahl_tag = int(sonne.sum())
print(f"  Anzahl Tageslicht-Teststunden: {anzahl_tag}")

if anzahl_tag == 0:
    print("  Keine Tageslicht-Teststunden vorhanden; MAE nicht berechenbar.")
else:
    y_tag = y_test_np[sonne]

    print(f"  Modell:                {mean_absolute_error(y_tag, prediction[sonne]):.1f} W")
    print(f"  Baseline Mittelwert:   {mean_absolute_error(y_tag, baseline[sonne]):.1f} W")

    if not baseline_stunde.isna().any():
        print(
            "  Baseline Stundenmedian: "
            f"{mean_absolute_error(y_tag, baseline_stunde_np[sonne]):.1f} W"
        )
    else:
        print("  Baseline Stundenmedian: nicht berechenbar (fehlender Trainingsmedian)")

print("\nCross-Validation nach Kalendermonaten:")

monate = df["Uhrzeit"].dt.to_period("M")
letzte_monate = sorted(monate.unique())[1:]

for monat in letzte_monate:
    cv_train_mask = df["Uhrzeit"] < monat.start_time
    cv_test_mask = monate == monat

    if not cv_train_mask.any() or not cv_test_mask.any():
        continue

    x_cv_train = df.loc[cv_train_mask, FEATURES]
    y_cv_train = df.loc[cv_train_mask, ZIEL]
    x_cv_test = df.loc[cv_test_mask, FEATURES]
    y_cv_test = df.loc[cv_test_mask, ZIEL]

    m_cv = RandomForestRegressor(
        n_estimators=300,
        random_state=42,
        n_jobs=-1,
    )

    m_cv.fit(x_cv_train, y_cv_train)
    p_cv = m_cv.predict(x_cv_test)

    monat_mae = mean_absolute_error(y_cv_test, p_cv)

    if len(y_cv_test) >= 2:
        monat_r2 = r2_score(y_cv_test, p_cv)
        r2_text = f"{monat_r2:.3f}"
    else:
        r2_text = "Nicht berechenbar (zu wenige Testdaten)"


    print(
        f"  {monat}: "
        f"{len(y_cv_test):,} Testzeilen, "
        f"MAE {monat_mae:.1f} W, "
        f"R² {r2_text}"
    )



wichtig = pd.Series(modell.feature_importances_, index=FEATURES).sort_values()
wichtig.plot(kind="barh", title="Feature Importance")
plt.tight_layout()
plt.savefig("ergebnisse/feature_importance_v6.png", dpi=150)
plt.close()

test_df["Predicted"] = prediction
test_df["Fehler"] = (test_df[ZIEL] - test_df["Predicted"]).abs()

print("\nMAE pro Monat im Testzeitraum:")
print(test_df.groupby("Monat")["Fehler"].mean().round(1))



letzte = test_df.tail(24*31)

plt.figure(figsize=(12, 5))
plt.plot(letzte["Uhrzeit"], letzte[ZIEL], label="Gemessene Leistung")
plt.plot(letzte["Uhrzeit"], letzte["Predicted"], label="Vorhergesagte Leistung")
plt.legend()
plt.title("Vorhersage vs. Messung (letzte 31 Tage)")
plt.tight_layout()
plt.savefig("ergebnisse/vorhersage_vs_messung_v9.png", dpi=150)
plt.close()

modell.fit(x, y)
with open("modelle/solar_modell.pkl", "wb") as f:
    pickle.dump({"modell": modell, "features": FEATURES, "solar_skalierung": SOLAR_SKALIERUNG}, f)
print("Modell und Features wurden in 'solar_modell.pkl' gespeichert.")