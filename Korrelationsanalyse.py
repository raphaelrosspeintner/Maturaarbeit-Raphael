import pandas as pd
import numpy as np
from pandas import DataFrame
import seaborn as sns
import matplotlib.pyplot as plt
import scipy.stats as stats
from scipy.stats import spearmanr
import statsmodels.api as sm
from statsmodels.formula.api import ols
from statsmodels.stats.outliers_influence import variance_inflation_factor
import pickle


dateien: list[str] = ["solar_und_wetter_kombiniert_part_1.csv", "solar_und_wetter_kombiniert_part_2.csv", "solar_und_wetter_kombiniert_part_3.csv"]
dateien.sort()
print(f"Gefundene Dateien: {dateien}\n")
entfernen: dict[str, list[int]] = {"solar_und_wetter_kombiniert_part_3.csv": [1189686, 1189689, 1189690, 1189692, 1189693, 1189694, 1189696, 1189698, 1189705, 1189706, 1189709, 1189712, 1189714, 1189717, 1189719, 1189721, 1189723, 1189724, 1189729, 1189732, 1189734, 1189736, 1189737, 1189740, 1189741, 1189742, 1189743, 1189745, 1189748, 1189750, 1189751, 1189753, 1189754, 1189755, 1189758, 1189760]} #Das sind falsche werte


dfs=[]
for datei in dateien:
    print(f"Lade Datei: {datei}")
    df = pd.read_csv(datei)
    print(f" --> {len(df):,} Zeilen geladen\n")

    dfs.append(df)
    print()

master_df: DataFrame = pd.concat(dfs, ignore_index=True)
print(f"Alle Dateien zusammengefügt: {len(master_df):,} Zeilen\n")


for datei in entfernen:
    if datei in dateien:
        zeilen_liste = entfernen[datei]
        vorher = len(master_df)
        master_df = master_df.drop(index=zeilen_liste, errors='ignore')
        print(f" --> Zeilen aus {datei} entfernt: {vorher - len(master_df)}")
print()


print("erste 5 Zeilen")
print(master_df.head())


print(f"Spalten ({len(master_df.columns)})")
print(master_df.columns.tolist())

print("Fehlende Weerte pro Spalte:")
print(master_df.isna().sum())
print()


master_df["Uhrzeit"] = pd.to_datetime(master_df["Uhrzeit"], format="mixed")
master_df["Stunde"] = master_df["Uhrzeit"].dt.hour
master_df["Monat"] = master_df["Uhrzeit"].dt.month

klare_tage = master_df[master_df["cloud_cover_total"] < 15]
tagesprofil = klare_tage.groupby("Stunde")["leistung_w"].agg(["mean", "median", "count"])
print(tagesprofil)

plt.figure(figsize=(10, 5))
plt.plot(tagesprofil.index, tagesprofil["mean"], marker="o")
plt.xlabel("Stunde des Tages")
plt.ylabel("Durchschnittliche Leistung [W]")
plt.title("Tagesprofil an klaren Tagen")
plt.grid(True)
plt.savefig("tagesprofil_verschattung.png", dpi=300)
plt.show(block=False)



df_numerisch: DataFrame = master_df.select_dtypes(include=[np.number])

print(f"Numerische Spalten gefunden: {df_numerisch.shape[1]}\n")
for spalte in df_numerisch.columns:
    print(f" - {spalte}")
print()

print("Korrelationsmatrix:")
korrelations_matrix: DataFrame = df_numerisch.corr()
print(korrelations_matrix)
print() 

print("Wie beinflussen die Wetterdaten die Solarproduktion?")

leistung_korr: pd.Series = korrelations_matrix["leistung_w"].sort_values(ascending=False)
print(f"{'Faktor':<30} {'Korrelation':<15} {'Interpretation':<30}\n")
for faktor, wert in leistung_korr.items():
    wert_gerundet = round(wert, 4)


    if wert > 0.8:
        interpretation = "sehr starke positiv"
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

#fig, achsen = plt.subplots(1, 2, figsize=(12, 5))

#sns.scatterplot(data=df_numerisch,x="cloud_cover_low", y="leistung_w", alpha=0.15, s=8, ax=achsen[0])

#achsen[0].set_title("Alle Daten (inkl. Nacht)")
#achsen[0].set_xlabel("Wolkenbedeckung (low) [%]")
#achsen[0].set_ylabel("Leistung [W]")

#df_tag_check = df_numerisch[df_numerisch["leistung_w"] > 0]
#sns.scatterplot(data=df_tag_check,x="cloud_cover_low", y="leistung_w", alpha=0.15, s=8, ax=achsen[1])
#achsen[1].set_title("Nur Tagesdaten")
##achsen[1].set_xlabel("Wolkenbedeckung (low) [%]")
#achsen[1].set_ylabel("Leistung [W]")

#plt.tight_layout()
#plt.savefig("Scatter_wolken_vergleich.png", dpi=300)
#plt.show(block=False)


print("Spearman Korrelation:")
print(f"{'Faktor':<30} {'Spearmanr':<15} {'P-Wert':<15}\n")

spearman_ergebnisse = {}
for spalte in df_numerisch.columns:
    if spalte == "leistung_w":
        continue
    gemeinsam = df_numerisch[[spalte, "leistung_w"]].dropna()
    korr, p_wert = spearmanr(gemeinsam[spalte], gemeinsam["leistung_w"])
    spearman_ergebnisse[spalte] = korr
    print(f"{spalte:<30} {korr:>+.4f}        {p_wert:.2e}")

print()


stufe_1 = df_numerisch.copy()
stufe_2 = master_df[master_df["gti"] > 20].copy()

verschattungsgrenze = 14
stufe_3 = stufe_2[stufe_2["Stunde"] >= verschattungsgrenze].copy()

mindest_schwelle = stufe_3["leistung_w"].quantile(0.05)
stufe_4 = stufe_3[stufe_3["leistung_w"] >= mindest_schwelle].copy()

print(f"Stufe 1: Alle Daten: {len(stufe_1):,} Zeilen")
print(f"Stufe 2: Gti > 20: {len(stufe_2):,} Zeilen")
print(f"Stufe 3: Nach Verschattungsgrenze: {len(stufe_3):,} Zeilen")
print(f"Stufe 4: Über Mindestschwelle: {len(stufe_4):,} Zeilen")
print()

wetter_spalten = ["temp_2m", "precipitation(mm)", "direct_radiation", "diffuse_radiation", "wind_speed_10m", "gti", "cloud_cover_total", "cloud_cover_low", "cloud_cover_mid", "cloud_cover_high"]

def berechne_korrelation(df, name):
    print(f"--- {name} (n={len(df):,}) ---")
    zeilen = []
    for spalte in wetter_spalten:
        gemeinsam = df[[spalte, "leistung_w"]].dropna()
        if len(gemeinsam) > 10:
            r, p = spearmanr(gemeinsam[spalte], gemeinsam["leistung_w"])
            zeilen.append({"Faktor": spalte, "Spearman_r": round(r, 4), "p-Wert": p})
    ergebnis = pd.DataFrame(zeilen).sort_values("Spearman_r", ascending=False)
    print(ergebnis.to_string(index=False))
    print()
    return ergebnis.set_index("Faktor")["Spearman_r"]

res_1 = berechne_korrelation(stufe_1, "Stufe 1: Alle Daten")
res_2 = berechne_korrelation(stufe_2, "Stufe 2: Gti > 20")
res_3 = berechne_korrelation(stufe_3, "Stufe 3: ohne Verschattung")
res_4 = berechne_korrelation(stufe_4, "Stufe 4: final")

vergleich = pd.DataFrame({"Stufe1_alle": res_1, "Stufe2_gti20": res_2, "Stufe3_ohne_Verschattung": res_3, "Stufe4_final": res_4})
print("Vergleich aller Filterstufen:")
print(vergleich)
vergleich.to_csv("Korrelations_vergleich_filterstufen.csv")
print()

stufe_4["performance_ratio"] = stufe_4["leistung_w"] / stufe_4["gti"]
stufe_4["performance_ratio"] = stufe_4["performance_ratio"].replace([np.inf, -np.inf], np.nan)
stufe_4 = stufe_4.dropna(subset=["performance_ratio"])

korr_pr_final = stufe_4[["performance_ratio"] + wetter_spalten[6:]].corr(method="spearman")
print("Korrelation der Performance-Ratio mit Wetterdaten:")
print(korr_pr_final["performance_ratio"].sort_values())
print()

print("Multible Regression: Einfluss von Wetterfaktoren auf Leistung")
print()

regressions_spalten = ["gti", "cloud_cover_low", "cloud_cover_mid", "cloud_cover_high", "temp_2m"]
df_regression = stufe_4[["leistung_w"] + regressions_spalten].dropna()
formel = "leistung_w ~ gti + cloud_cover_low + cloud_cover_mid + cloud_cover_high + temp_2m"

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

print("Modell ohne GTI:")
print()
formel_2 = "leistung_w ~ cloud_cover_low + cloud_cover_mid + cloud_cover_high + temp_2m"
model_ohne_gti = ols(formel_2, data=df_regression).fit()
print(f"R-squared: {model_ohne_gti.rsquared:.4f}")
print(model_ohne_gti.params)
print()

print("Wolken -> GTI")
print()
formel_3 = "gti ~ cloud_cover_low + cloud_cover_mid + cloud_cover_high"
model_wolken_gti = ols(formel_3, data=stufe_4).fit()
print(f"R-squared: {model_wolken_gti.rsquared:.4f}")
print(model_wolken_gti.params)
print()


with open("korrelationsanalyse_model.pkl", "wb") as datei:
    pickle.dump(model, datei)

print("Modell gespeichert: korrelationsanalyse_model.pkl")