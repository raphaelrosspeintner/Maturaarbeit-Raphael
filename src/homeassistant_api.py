import os
import requests
import pandas as pd
from dotenv import load_dotenv
from solar_konfiguration import skaliere_solarleistung

load_dotenv()

Homeassist_URL = os.getenv("HA_URL")
Homeassist_TOKEN = os.getenv("HA_TOKEN")
Homeassist_SENSOR = os.getenv("HA_SENSOR")

HEADERS = {
    "Authorization": f"Bearer {Homeassist_TOKEN}",
    "Content-Type": "application/json",
}


def hole_aktuelle_leistung():
    url = f"{Homeassist_URL}/api/states/{Homeassist_SENSOR}"
    try:
        antwort = requests.get(url, headers=HEADERS, timeout=10)
        antwort.raise_for_status()
    except requests.RequestException as fehler:
        print(f"Verbindung zu Home Assistant fehlgeschlagen: {fehler}")
        return None

    daten = antwort.json()
    Messwert = daten["state"]

    if Messwert in ("unavailable", "unknown"):
        print(f"Sensor liefert keine Daten (Status: {Messwert})")
        return None

    return {
        "zeit": pd.to_datetime(daten["last_changed"]).tz_convert("Europe/Zurich"),
        "leistung_w": skaliere_solarleistung(float(Messwert)),
    }


def hole_verlauf(start, ende):
    url = f"{Homeassist_URL}/api/history/period/{start}"
    params = {
        "filter_entity_id": Homeassist_SENSOR,
        "end_time": ende,
    }
    try:
        antwort = requests.get(url, headers=HEADERS, params=params, timeout=30)
        antwort.raise_for_status()
    except requests.RequestException as fehler:
        print(f"Verlauf konnte nicht geladen werden: {fehler}")
        return None

    rohdaten = antwort.json()
    if not rohdaten:
        return None

    df = pd.DataFrame(rohdaten[0])
    df = df[~df["state"].isin(["unavailable", "unknown"])].copy()
    df["leistung_w"] = skaliere_solarleistung(df["state"].astype(float))
    df["zeit"] = pd.to_datetime(df["last_updated"], utc=True, format="ISO8601").dt.tz_convert("Europe/Zurich")
    return df[["zeit", "leistung_w"]]


if __name__ == "__main__":
    wert = hole_aktuelle_leistung()
    if wert is None:
        print("Keine Live-Daten verfügbar (Panels evtl. ausgefallen).")
    else:
        print(f"{wert['zeit']}: {wert['leistung_w']} W (skaliert)")

    verlauf = hole_verlauf("2026-11-22T17:00:00.000Z", "2026-11-22T20:00:00.000Z")
    if verlauf is not None:
        print(verlauf.head())