import pickle
import pandas as pd
import numpy as np
import openmeteo_requests
import requests_cache
from retry_requests import retry
from pvlib import solarposition

LATITUDE = 47.14514783161517
LONGITUDE = 8.42662111072889
ZEITZONE = "Europe/Zurich"
MODELL_DATEI = "solar_modell.pkl"


def hole_wetter_forecast(tage=3):
    cache_session = requests_cache.CachedSession('.cache', expire_after=3600)
    retry_session = retry(cache_session, retries=5, backoff_factor=0.2)
    openmeteo = openmeteo_requests.Client(session=retry_session)

    url = "https://api.open-meteo.com/v1/forecast"
    params = {
        "latitude": 47.14,
        "longitude": 8.440001,
        "hourly": ["temperature_2m", "is_day", "precipitation",
                   "wind_speed_10m", "cloud_cover",
                   "cloud_cover_low", "cloud_cover_mid", "cloud_cover_high",
                   "global_tilted_irradiance", "diffuse_radiation",
                   "direct_radiation"],
        "timezone": "Europe/Berlin",
        "forecast_days": tage,
        "tilt": 37,
        "azimuth": 61,
    }
    response = openmeteo.weather_api(url, params=params)[0]
    hourly = response.Hourly()

    daten = {
        "Uhrzeit": pd.date_range(
            start=pd.to_datetime(hourly.Time(), unit="s", utc=True),
            end=pd.to_datetime(hourly.TimeEnd(), unit="s", utc=True),
            freq=pd.Timedelta(seconds=hourly.Interval()),
            inclusive="left"
        ).tz_convert(response.Timezone().decode())
    }

    namen = ["temp_2m", "is_day", "precipitation(mm)", "wind_speed_10m",
             "cloud_cover_total", "cloud_cover_low", "cloud_cover_mid",
             "cloud_cover_high", "global_tilted_irradiance",
             "diffuse_radiation", "direct_radiation"]
    for i, name in enumerate(namen):
        daten[name] = hourly.Variables(i).ValuesAsNumpy()

    df = pd.DataFrame(daten)
    df["Uhrzeit"] = df["Uhrzeit"].dt.tz_localize(None)
    return df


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
    with open(pfad, "rb") as f:
        inhalt = pickle.load(f)
    return inhalt["modell"], inhalt["features"]


def berechne_prognose(tage=3):
    modell, features = lade_modell()
    df = hole_wetter_forecast(tage)
    df = fuege_zeitfeatures_hinzu(df)

    fehlend = [f for f in features if f not in df.columns]
    if fehlend:
        raise ValueError(f"Fehlende Features: {fehlend}")

    df = df.dropna(subset=features).reset_index(drop=True)
    df["leistung_prognose"] = modell.predict(df[features])
    df["leistung_prognose"] = df["leistung_prognose"].clip(lower=0).round(1)
    return df


if __name__ == "__main__":
    prognose = berechne_prognose()
    print(prognose[["Uhrzeit", "global_tilted_irradiance", "cloud_cover_total",
                    "leistung_prognose"]].to_string(index=False))
    prognose.to_csv("prognose_aktuell.csv", index=False)
    print(f"\nGespeichert: prognose_aktuell.csv ({len(prognose)} Stunden)")