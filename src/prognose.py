import pickle
import pandas as pd
from openmeteo_api import hole_wetterdaten
from pvlib import solarposition
from solar_konfiguration import SOLAR_SKALIERUNG


LATITUDE = 47.14514783161517
LONGITUDE = 8.42662111072889
ZEITZONE = "Europe/Zurich"
MODELL_DATEI = "modelle/solar_modell.pkl"



def fuege_zeitfeatures_hinzu(df):
    df = df.copy()
    df["Stunde"] = df["Uhrzeit"].dt.hour

    zeit_lokal = df["Uhrzeit"].dt.tz_localize(ZEITZONE, ambiguous="NaT", nonexistent="NaT")
    pos = solarposition.get_solarposition(zeit_lokal, latitude=LATITUDE, longitude=LONGITUDE)
    df["sonnen_azimuth"] = pos["azimuth"].values
    df["sonnen_elevation"] = pos["elevation"].values
    return df


def lade_modell(pfad=MODELL_DATEI):
    with open(pfad, "rb") as datei:
        inhalt = pickle.load(datei)
    features = inhalt["features"]  
    gespeichert = inhalt.get("solar_skalierung")
    if gespeichert is None:
        raise ValueError("Im gespeicherten Modell fehlt 'solar_skalierung'. Bitte neu trainieren.")
    if float(gespeichert) != float(SOLAR_SKALIERUNG):
        raise ValueError(
            f"Modell wurde mit Skalierung {gespeichert} trainiert, "
            f"aktuell ist {SOLAR_SKALIERUNG}. Bitte neu trainieren."
        )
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
    fehlende_stunden = int(werte.isna().sum())
    return werte.fillna(0).tolist(), fehlende_stunden

if __name__ == "__main__":
    prognose = berechne_prognose()
    print(prognose[["Uhrzeit", "global_tilted_irradiance", "cloud_cover_total",
                    "leistung_prognose"]].to_string(index=False))
    prognose.to_csv("daten/verarbeitet/prognose_aktuell_v3.csv", index=False)
    print(f"\nGespeichert: prognose_aktuell.csv ({len(prognose)} Stunden)")