import pandas as pd
import numpy as np
from pandas import DataFrame
import seaborn as sns
import matplotlib.pyplot as plt
import scipy.stats as stats
from scipy.stats import spearmanr
import statsmodels.api as sm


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

# Drop invalid rows after concatenation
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

fig, achsen = plt.subplots(1, 2, figsize=(12, 5))

sns.scatterplot(data=df_numerisch,x="cloud_cover_low", y="leistung_w", alpha=0.15, s=8, ax=achsen[0])

achsen[0].set_title("Alle Daten (inkl. Nacht)")
achsen[0].set_xlabel("Wolkenbedeckung (low) [%]")
achsen[0].set_ylabel("Leistung [W]")

df_tag_check = df_numerisch[df_numerisch["leistung_w"] > 0]
sns.scatterplot(data=df_tag_check,x="cloud_cover_low", y="leistung_w", alpha=0.15, s=8, ax=achsen[1])
achsen[1].set_title("Nur Tagesdaten")
achsen[1].set_xlabel("Wolkenbedeckung (low) [%]")
achsen[1].set_ylabel("Leistung [W]")

plt.tight_layout()
plt.savefig("Scatter_wolken_vergleich.png", dpi=300)
plt.show(block=False)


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


print("Performance Ratio")

df_tag = df_numerisch[df_numerisch["gti"] > 20].copy()
print(f"Anzahl Zeilen mit gti > 20: {len(df_tag):,} von {len(df_numerisch):,}\n")

df_tag["performance_ratio"] = df_tag["leistung_w"] / df_tag["gti"]
korr_pr = df_tag[["performance_ratio", "cloud_cover_low", "cloud_cover_mid", "cloud_cover_high", "cloud_cover_total"]].corr(method="spearman")

print("Spearman Korrelation mit Performance Ratio: ")
print(korr_pr["performance_ratio"].sort_values())
print()

print("Sonnenzeiten auf Balkon ohne Schatten ab 14-16 Uhr")
master_df["Uhrzeit"] = pd.to_datetime(master_df["Uhrzeit"])
master_df["Stunde"] = master_df["Uhrzeit"].dt.hour

df_sonnenfenster = master_df[(master_df["Stunde"] >= 14) & (master_df["Stunde"] <= 16)]
df_sonnenfenster_numerisch = df_sonnenfenster.select_dtypes(include=[np.number])
print(f"Anzahl Zeilen zwischen 14 und 16 Uhr: {len(df_sonnenfenster_numerisch):,}\n")

korr_sonnenfenster = df_sonnenfenster_numerisch[["leistung_w", "cloud_cover_low", "cloud_cover_mid", "cloud_cover_high", "cloud_cover_total"]].corr(method="spearman")
print("Spearman Korrelation nur Sonnenzeiten:")

print(korr_sonnenfenster)
print()