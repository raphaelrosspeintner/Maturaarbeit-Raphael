import pickle
import pandas as pd

from openmeteo_api import hole_wetterdaten

from retry_requests import retry
from pvlib import solarposition
from solar_konfiguration import SOLAR_SKALIERUNG
from pathlib import Path

LATITUDE = 47.14514783161517
LONGITUDE = 8.42662111072889
ZEITZONE = "Europe/Zurich"
MODELL_DATEI = "modelle/solar_modell.pkl"
TRAININGS_FEATURES = [
    "temp_2m", "is_day", "precipitation(mm)", "wind_speed_10m",
    "cloud_cover_total", "cloud_cover_low", "cloud_cover_mid",
    "cloud_cover_high", "global_tilted_irradiance", "diffuse_radiation",
    "direct_radiation", "Stunde", "Monat", "sonnen_azimuth",
    "sonnen_elevation",
]


def fuege_zeitfeatures_hinzu(df):
    df = df.copy()
    df["Stunde"] = df["Uhrzeit"].dt.hour
    df["Monat"] = df["Uhrzeit"].dt.month

    zeit_lokal = df["Uhrzeit"].dt.tz_localize(ZEITZONE, ambiguous="NaT", nonexistent="NaT")
    pos = solarposition.get_solarposition(zeit_lokal, latitude=LATITUDE, longitude=LONGITUDE)
    df["sonnen_azimuth"] = pos["azimuth"].values
    df["sonnen_elevation"] = pos["elevation"].values
    return df


def lade_modell(pfad=MODELL_DATEI):
    with open(pfad, "rb") as datei:
        inhalt = pickle.load(datei)
    features = inhalt["features"]  
    if list(features) != TRAININGS_FEATURES:
        raise ValueError("Die Modell-Features stimmen nicht mit den Trainings-Features überein.")
    return inhalt["modell"], list(features)


def berechne_prognose(tage=3):
    modell, features = lade_modell()
    df = hole_wetterdaten(tage)
    df = fuege_zeitfeatures_hinzu(df)

    fehlend = [name for name in features if name not in df.columns]
    if fehlend:
        raise ValueError(f"Fehlende Wetter-Features: {fehlend}")

    df = df.dropna(subset=features).reset_index(drop=True)
    werte = pd.Series(modell.predict(df[features]), index=df.index)
    df["leistung_prognose"] = werte.clip(lower=0).round(1)
    return df


def hole_live_prognose(tage=3):
    df = berechne_prognose(tage)
    if df.empty:
        raise ValueError("Open-Meteo lieferte keine verwendbaren Prognosestunden.")

    start = df["Uhrzeit"].min().normalize()
    ende = start + pd.Timedelta(days=tage)
    stunden = pd.date_range(start=start, end=ende, freq="h", inclusive="left")
    werte = df.set_index("Uhrzeit")["leistung_prognose"].reindex(stunden)
    return werte.fillna(0).tolist()

if __name__ == "__main__":
    prognose = berechne_prognose()
    print(prognose[["Uhrzeit", "global_tilted_irradiance", "cloud_cover_total",
                    "leistung_prognose"]].to_string(index=False))
    prognose.to_csv("daten/verarbeitet/prognose_aktuell_v2.csv", index=False)
    print(f"\nGespeichert: prognose_aktuell.csv ({len(prognose)} Stunden)")