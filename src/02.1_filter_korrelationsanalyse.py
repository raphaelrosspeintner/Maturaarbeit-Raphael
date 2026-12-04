import pandas as pd
import numpy as np
from pandas import DataFrame
import matplotlib.pyplot as plt
from scipy.stats import spearmanr
import statsmodels.api as sm
from statsmodels.formula.api import ols
from statsmodels.stats.outliers_influence import variance_inflation_factor
import pickle
from solar_konfiguration import SOLAR_SKALIERUNG

FILTER_AKTIV = True
START_DATUM = "2025-10-01"
MAX_DATUM = "2026-10-17"
AUSSCHLUSS_START = "2026-08-11"
AUSSCHLUSS_ENDE = "2026-08-14"

datei = "daten/verarbeitet/solar_und_wetter_merged_v4.csv"
master_df: DataFrame = pd.read_csv(datei)
print(f"Datei geladen: {datei} ({len(master_df):,} Zeilen), Solarwerte skaliert x{SOLAR_SKALIERUNG}\n")




print("erste 5 Zeilen")
print(master_df.head())


print(f"Spalten ({len(master_df.columns)})")
print(master_df.columns.tolist())

print("Fehlende Weerte pro Spalte:")
print(master_df.isna().sum())
print()


master_df["Uhrzeit"] = pd.to_datetime(master_df["Uhrzeit"], format="mixed")
zeilen_vor_filter = len(master_df)
if FILTER_AKTIV:
    ende_exklusiv = pd.Timestamp(MAX_DATUM) + pd.Timedelta(days=1)
    master_df = master_df[
        (master_df["Uhrzeit"] >= START_DATUM)
        & (master_df["Uhrzeit"] < ende_exklusiv)
        & ~(
            (master_df["Uhrzeit"] >= AUSSCHLUSS_START)
            & (master_df["Uhrzeit"] < AUSSCHLUSS_ENDE)
        )
    ].copy()
print(f"Zeilen vor Filter: {zeilen_vor_filter:,}")
print(f"Zeilen nach Filter: {len(master_df):,}")

master_df["Stunde"] = master_df["Uhrzeit"].dt.hour
master_df["Monat"] = master_df["Uhrzeit"].dt.month

klare_tage = master_df[master_df["cloud_cover_total"] < 15]
tagesprofil = klare_tage.groupby("Stunde")["leistung_mittel"].agg(["mean", "count"])
print(tagesprofil)

plt.figure(figsize=(10, 5))
plt.plot(tagesprofil.index, tagesprofil["mean"], marker="o")
plt.xlabel("Stunde des Tages")
plt.ylabel("Durchschnittliche Solarleistung [W, skaliert]")
plt.title("Tagesprofil an klaren Tagen (mit Zeitfilter)")
plt.grid(True)
plt.savefig("ergebnisse/tagesprofil_verschattung_v4_gefiltert_mittel.png", dpi=300)
plt.show(block=False)




df_numerisch: DataFrame = master_df.select_dtypes(include=[np.number])
df_numerisch = df_numerisch.drop(columns=["solar_skalierung"], errors="ignore")


print(f"Numerische Spalten gefunden: {df_numerisch.shape[1]}\n")
for spalte in df_numerisch.columns:
    print(f" - {spalte}")
print()

print("Korrelationsmatrix:")
korrelations_matrix: DataFrame = df_numerisch.corr()
print(korrelations_matrix)
print() 

print("Wie beinflussen die Wetterdaten die Solarproduktion?")

leistung_korr: pd.Series = korrelations_matrix["leistung_mittel"].sort_values(ascending=False)
print(f"{'Faktor':<30} {'Korrelation':<15} {'Interpretation':<30}\n")
for faktor, wert in leistung_korr.items():
    wert_gerundet = round(wert, 4)


    if wert > 0.8:
        interpretation = "sehr stark positiv"
    elif wert > 0.5:
        interpretation = "stark positiv"
    elif wert > 0.2:
        interpretation = "mittel positiv"
    elif wert > 0:
        interpretation = "schwach positiv"
    elif wert > -0.2:
        interpretation = "schwache negativ"
    elif wert > -0.3:
        interpretation = "mittel negativ"
    elif wert > -0.8:
        interpretation = "stark negativ"
    else:
        interpretation = "sehr stark negativ"
    
    print(f"{faktor:<30} {wert_gerundet:>+.4f} {interpretation}")

print()

print("Spearman Korrelation:")
print(f"{'Faktor':<30} {'Spearmanr':<15} {'P-Wert':<15}\n")

spearman_ergebnisse = {}
for spalte in df_numerisch.columns:
    if spalte == "leistung_mittel":
        continue
    gemeinsam = df_numerisch[[spalte, "leistung_mittel"]].dropna()
    korr, p_wert = spearmanr(gemeinsam[spalte], gemeinsam["leistung_mittel"])
    spearman_ergebnisse[spalte] = korr
    print(f"{spalte:<30} {korr:>+.4f}        {p_wert:.2e}")

print()


stufe_1 = master_df.copy()
stufe_2 = stufe_1[stufe_1["global_tilted_irradiance"] > 20].copy()

verschattungsgrenze = 14
stufe_3 = stufe_2[stufe_2["Stunde"] >= verschattungsgrenze].copy()

mindest_schwelle = stufe_3["leistung_mittel"].quantile(0.05)
print("Schwelle (5%-Quantil):", mindest_schwelle)
print("Minimum:", stufe_3["leistung_mittel"].min())
print("Anteil == Minimum:", (stufe_3["leistung_mittel"] == stufe_3["leistung_mittel"].min()).mean())
print("Anzahl < Schwelle:", (stufe_3["leistung_mittel"] < mindest_schwelle).sum())
stufe_4 = stufe_3[stufe_3["leistung_mittel"] >= mindest_schwelle].copy()

print(f"Stufe 1: Alle Daten: {len(stufe_1):,} Zeilen")
print(f"Stufe 2: Global Tilting Irradiance > 20: {len(stufe_2):,} Zeilen")
print(f"Stufe 3: Nach Verschattungsgrenze: {len(stufe_3):,} Zeilen")
print(f"Stufe 4: Über Mindestschwelle: {len(stufe_4):,} Zeilen")
print()

wetter_spalten = [
    "temp_2m", "precipitation(mm)", "wind_speed_10m", "cloud_cover_total",
    "cloud_cover_low", "cloud_cover_mid", "cloud_cover_high", 
    "global_tilted_irradiance", "diffuse_radiation", "direct_radiation"
]

def berechne_korrelation(df, name):
    print(f"--- {name} (n={len(df):,}) ---")
    zeilen = []
    for spalte in wetter_spalten:
        gemeinsam = df[[spalte, "leistung_mittel"]].dropna()
        if len(gemeinsam) > 10:
            r, p = spearmanr(gemeinsam[spalte], gemeinsam["leistung_mittel"])
            zeilen.append({"Faktor": spalte, "Spearman_r": round(r, 4), "p-Wert": p})
    ergebnis = pd.DataFrame(zeilen).sort_values("Spearman_r", ascending=False)
    print(ergebnis.to_string(index=False))
    print()
    return ergebnis.set_index("Faktor")["Spearman_r"]

res_1 = berechne_korrelation(stufe_1, "Stufe 1: Alle Daten")
res_2 = berechne_korrelation(stufe_2, "Stufe 2: Global Tilting Irradiance > 20")
res_3 = berechne_korrelation(stufe_3, "Stufe 3: ohne Verschattung")
res_4 = berechne_korrelation(stufe_4, "Stufe 4: final")

vergleich = pd.DataFrame({"Stufe1_alle": res_1, "Stufe2_global_tilted_irradiance20": res_2, "Stufe3_ohne_Verschattung": res_3, "Stufe4_final": res_4})
print("Vergleich aller Filterstufen:")
print(vergleich)
vergleich.to_csv("daten/verarbeitet/Korrelations_vergleich_filterstufen_v5_gefiltert_mittel.csv")
print()

stufe_4["performance_ratio"] = stufe_4["leistung_mittel"] / stufe_4["global_tilted_irradiance"]
stufe_4["performance_ratio"] = stufe_4["performance_ratio"].replace([np.inf, -np.inf], np.nan)
stufe_4 = stufe_4.dropna(subset=["performance_ratio"])

korr_pr_final = stufe_4[["performance_ratio"] + wetter_spalten[6:]].corr(method="spearman")
print("Korrelation der Performance-Ratio mit Wetterdaten:")
print(korr_pr_final["performance_ratio"].sort_values())
print()

print("Multible Regression: Einfluss von Wetterfaktoren auf Leistung")
print()

regressions_spalten = ["global_tilted_irradiance", "cloud_cover_low", "cloud_cover_mid", "cloud_cover_high", "temp_2m"]
df_regression = stufe_4[["leistung_mittel"] + regressions_spalten].dropna()
formel = "leistung_mittel ~ global_tilted_irradiance + cloud_cover_low + cloud_cover_mid + cloud_cover_high + temp_2m"

model = ols(formel, data=df_regression).fit()
print(model.params)
print()
print(model.summary())
print()
print(df_regression[regressions_spalten].corr())
print()

print("VIF-Analyese:")
print()
x = df_regression[regressions_spalten]
x_mit_konstante = sm.add_constant(x)
vif_daten = pd.DataFrame()
vif_daten["Variable"] = x_mit_konstante.columns
vif_daten["VIF"] = [variance_inflation_factor(x_mit_konstante.values, i) for i in range(x_mit_konstante.shape[1])]
print(vif_daten)
print()

print("Modell ohne Global Tilting Irradiance:")
print()
formel_2 = "leistung_mittel ~ cloud_cover_low + cloud_cover_mid + cloud_cover_high + temp_2m"
model_ohne_gti = ols(formel_2, data=df_regression).fit()
print(f"R-squared: {model_ohne_gti.rsquared:.4f}")
print(model_ohne_gti.params)
print()

print("Wolken -> Global Tilting Irradiance")
print()
formel_3 = "global_tilted_irradiance ~ cloud_cover_low + cloud_cover_mid + cloud_cover_high"
model_wolken_gti = ols(formel_3, data=stufe_4).fit()
print(f"R-squared: {model_wolken_gti.rsquared:.4f}")
print(model_wolken_gti.params)
print()


with open("modelle/korrelationsanalyse_model_v2_gefiltert.pkl", "wb") as datei:
    pickle.dump(model, datei)

print("Modell gespeichert: korrelationsanalyse_model_v2_gefiltert.pkl")