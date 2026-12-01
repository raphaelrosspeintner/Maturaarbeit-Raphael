import pandas as pd
import matplotlib.pyplot as plt
from pathlib import Path
from solar_konfiguration import SOLAR_SKALIERUNG, skaliere_solarleistung

Path("ergebnisse").mkdir(parents=True, exist_ok=True)
Path("daten/verarbeitet").mkdir(parents=True, exist_ok=True)

def ladesolar(pfad):
    df = pd.read_csv(pfad)

    if "state" in df.columns:
        zeit = pd.to_datetime(df["last_changed"])
        zeit = zeit.dt.tz_localize("Europe/Zurich", ambiguous="NaT", nonexistent="NaT")
        leistung = df["state"]
    elif "power (Watt)" in df.columns:
        zeit = pd.to_datetime(df["time"])
        if zeit.dt.tz is None:
            zeit = zeit.dt.tz_localize('Europe/Zurich', ambiguous='NaT')
        leistung = df["power (Watt)"]
    else:
        raise ValueError(f"Die CSV-Datei {pfad!r} enthält keine erwarteten "
            "Zeit- und Leistungsspalten.")

    zeit = zeit.dt.tz_localize(None)
    leistung = pd.to_numeric(leistung, errors="coerce")
    out = pd.DataFrame({"Uhrzeit": zeit, "leistung_w": skaliere_solarleistung(leistung)})
    return out.dropna(subset=["Uhrzeit", "leistung_w"]).sort_values("Uhrzeit").reset_index(drop=True)

solar_a = ladesolar("daten/roh/Solarzellen Daten/Solardaten 1. Juni 25 - 31. Mai 26.csv")
solar_b = ladesolar("daten/roh/Solarzellen Daten/Solardaten 1. Mai 26 - 31. Juli 26.csv")
solar_c = ladesolar("daten/roh/Solarzellen Daten/Solardaten 1. Nov 25 - 31. Okt 26.csv")

solar_a["_quelle"] = "solar_a"
solar_a["_prioritaet"] = 1

solar_b["_quelle"] = "solar_b"
solar_b["_prioritaet"] = 2

solar_c["_quelle"] = "solar_c"
solar_c["_prioritaet"] = 3

df_solar = pd.concat(
    [solar_a, solar_b, solar_c],
    ignore_index=True,).sort_values("Uhrzeit").reset_index(drop=True)

doppelte_zeitstempel = int(
    df_solar.duplicated(subset=["Uhrzeit"], keep="first").sum()
)

print("Solardaten geladen:")
print(
    f"Datei Juni 25 – Mai 26: {len(solar_a)} Zeilen, "
    f"{solar_a['Uhrzeit'].min()} bis {solar_a['Uhrzeit'].max()}"
)
print(
    f"Datei Mai 26 – Juli 26: {len(solar_b)} Zeilen, "
    f"{solar_b['Uhrzeit'].min()} bis {solar_b['Uhrzeit'].max()}"
)
print(
    f"Datei November 25 – Oktober 26: {len(solar_c)} Zeilen, "
    f"{solar_c['Uhrzeit'].min()} bis {solar_c['Uhrzeit'].max()}"
)
print(
    f"Zusammengeführt: {len(df_solar)} Rohzeilen; "
    f"{doppelte_zeitstempel} zusätzliche gleiche Zeitstempel."
)
print(
    f"Gesamtzeitraum: {df_solar['Uhrzeit'].min()} "
    f"bis {df_solar['Uhrzeit'].max()}\n"
)

if df_solar.empty:
    raise ValueError("Es wurden keine gültigen Solardaten geladen.")


print(f"Verteilung der Solarleistung (skaliert x{SOLAR_SKALIERUNG}):")
print(df_solar["leistung_w"].describe())
print(df_solar["leistung_w"].quantile([0.5, 0.9, 0.99, 0.999]))

plt.figure(figsize=(10, 5))
df_solar["leistung_w"].hist(bins=200)
plt.yscale("log")
plt.xlabel("Skalierte Solarleistung [W]")
plt.ylabel("Anzahl Messwerte (log)")
plt.title("Verteilung der Solarleistung (skaliert)")
plt.savefig("ergebnisse/verteilung_leistung_v3.png", dpi=300)
plt.close()

GRENZE_W = 2000 * SOLAR_SKALIERUNG

unplausibel = df_solar[(df_solar["leistung_w"] > GRENZE_W) | (df_solar["leistung_w"] < 0)].copy()

print(
    f"\nUnplausible Werte: {len(unplausibel)} "
    f"({len(unplausibel) / len(df_solar) * 100:.3f}%)"
)

print("\nGrösste unplausible Werte:")
print(
    unplausibel
    .sort_values("leistung_w", ascending=False)
    .head(36)
)

unplausibel["Datum"] = unplausibel["Uhrzeit"].dt.date
print("\nUnplausible Werte pro Tag:")
print(unplausibel.groupby("Datum")["leistung_w"].agg(["count", "max"]))


unplausibel.to_csv("daten/verarbeitet/entfernte_ausreisser_v3.csv", index=False)

df_solar = df_solar[(df_solar["leistung_w"] >= 0) & (df_solar["leistung_w"] <= GRENZE_W)].copy()

if df_solar.empty:
    raise ValueError(
        "Nach dem Entfernen unplausibler Werte sind keine Solardaten übrig."
    )

df_solar["Zeitabstand_Stunde"] = df_solar["Uhrzeit"].dt.floor("h")

df_solar_h_alle = (
    df_solar
    .groupby(
        ["Zeitabstand_Stunde", "_quelle", "_prioritaet"],
        as_index=False,
    )
    .agg(
        leistung_mittel=("leistung_w", "mean"),
        leistung_median=("leistung_w", "median"),
        anzahl_messwerte=("leistung_w", "count"),
    )
)

df_solar_h = (
    df_solar_h_alle
    .sort_values(["Zeitabstand_Stunde", "_prioritaet"])
    .drop_duplicates(
        subset=["Zeitabstand_Stunde"],
        keep="last",
    )
    .drop(columns=["_prioritaet"])
    .rename(columns={"_quelle": "solar_quelle"})
    .reset_index(drop=True)
)

if df_solar_h.empty:
    raise ValueError("Nach der Stundenaggregation sind keine Solarwerte übrig.")


df_solar_h["leistung_mittel"] = df_solar_h["leistung_mittel"].round(1)
df_solar_h["leistung_median"] = df_solar_h["leistung_median"].round(1)


print("\n--- Diagnose Solarstunden ---")
print(
    df_solar_h.groupby(
        df_solar_h["Zeitabstand_Stunde"].dt.to_period("M")
    )
    .agg(
        stunden=("anzahl_messwerte", "count"),
        messwerte_median=("anzahl_messwerte", "median"),
        messwerte_max=("anzahl_messwerte", "max"),
    )
)

print("\nAusgewählte Quelle pro Datei:")
print(df_solar_h["solar_quelle"].value_counts(dropna=False))

print("\nAusgewählte Quelle pro Monat:")
print(
    df_solar_h.groupby(
        [
            df_solar_h["Zeitabstand_Stunde"].dt.to_period("M"),
            "solar_quelle",
        ]
    )
    .size()
    .to_string()
)


df_solar_h["datenquelle"] = "dicht"
df_solar_h.loc[
    df_solar_h["anzahl_messwerte"] < 5,
    "datenquelle",
] = "stunde"

vor_filter = len(df_solar_h)
ist_stundenwert = df_solar_h["anzahl_messwerte"] == 1
ist_dicht_ok = df_solar_h["anzahl_messwerte"] >= 5

df_solar_h = df_solar_h[
    ist_stundenwert | ist_dicht_ok
].copy()

print(
    f"\nStundenwerte: {vor_filter}, "
    f"davon verworfen (2–4 Messwerte): {vor_filter - len(df_solar_h)}"
)
print(df_solar_h["datenquelle"].value_counts())


def lade_wetter_1h(pfad):
    df = pd.read_csv(pfad, skiprows=3, encoding="utf_8")
    df["time"] = pd.to_datetime(df["time"])
    df.columns = [
        "time", "temp_2m","is_day", "precipitation(mm)", "wind_speed_10m", 
        "cloud_cover_total", "cloud_cover_low", "cloud_cover_mid", 
        "cloud_cover_high", "global_tilted_irradiance", "diffuse_radiation",
        "direct_radiation"
        ]
    return df


wetter_1h_a = lade_wetter_1h("daten/roh/Wetter Daten/Wetter hourly Forecast 6h _ 1.6.25 - 17.10.26 .csv")
wetter_1h_b = lade_wetter_1h("daten/roh/Wetter Daten/Wetter hourly Forecast 6h _ 18.10.26 - 29.10.26.csv")
df_wetter_hourly = pd.concat([wetter_1h_a, wetter_1h_b], ignore_index=True)
df_wetter_hourly = df_wetter_hourly.drop_duplicates(subset=["time"]).sort_values("time").reset_index(drop=True)

nat_hourly = df_wetter_hourly["time"].isna().sum()



print("\nWetterdaten geladen:")
print(f"NaT-Werte in 1h-Wetterdaten: {nat_hourly}\n")


master_df = pd.merge(df_solar_h, df_wetter_hourly, left_on="Zeitabstand_Stunde", right_on="time", how="inner")

print("Daten kombiniert:")
print(f"Solar-Stundenwerte vor Merge: {len(df_solar_h)}")
print(f"Nach Merge mit 1h-Wetter: {len(master_df)}")
verlust = len(df_solar_h) - len(master_df)
verlust_prozent = verlust / len(df_solar_h) * 100 if len(df_solar_h) else 0
print(f"Verlorene Stundenwerte: {verlust} ({verlust_prozent:.1f}%)\n")

master_df = master_df.rename(columns={"Zeitabstand_Stunde": "Uhrzeit"})

print("Letze 5 Zeilen der Master-Tabelle:")
kontroll_spalten = [
    "time","leistung_mittel", "leistung_median", "temp_2m","is_day", 
    "precipitation(mm)", "wind_speed_10m", "cloud_cover_total", 
    "cloud_cover_low", "cloud_cover_mid", "cloud_cover_high", 
    "global_tilted_irradiance", "diffuse_radiation", "direct_radiation"
    ]
print(master_df[kontroll_spalten].tail())


master_df = master_df.dropna(subset=["time"])
print(f"Master-Tabelle nach entfernen von NaT-Werten: {len(master_df)}\n")

for col in master_df.columns:
    if pd.api.types.is_datetime64_any_dtype(master_df[col]):
        if master_df[col].dt.tz is not None:
            master_df[col] = master_df[col].dt.tz_localize(None)

print("Statistische Übersicht der relevanten Spalten:")
statistik_spalten = [
    "leistung_mittel", "leistung_median", "temp_2m","is_day", 
    "precipitation(mm)", "wind_speed_10m", "cloud_cover_total", 
    "cloud_cover_low", "cloud_cover_mid", "cloud_cover_high", 
    "global_tilted_irradiance", "diffuse_radiation", "direct_radiation"
]
print(master_df[statistik_spalten].describe())

ausgabe_datei = "daten/verarbeitet/solar_und_wetter_merged_v4.csv"
master_df.to_csv(ausgabe_datei, index=False)

print(f"\nGespeichert: {ausgabe_datei} ({len(master_df):,} Zeilen)")
print(f"Zeitbereich: {master_df['Uhrzeit'].min()} bis {master_df['Uhrzeit'].max()}")