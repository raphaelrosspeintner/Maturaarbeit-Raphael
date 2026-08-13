import pandas as pd
import numpy as np

dateien = ["solar_und_wetter_kombiniert_part_1.csv", "solar_und_wetter_kombiniert_part_2.csv", "solar_und_wetter_kombiniert_part_3.csv"]
dateien.sort()

print(f"Gefundene Dateien: {dateien}\n")

dfs=[]
for datei in dateien:
    print(f"Lade Datei: {datei}")
    df = pd.read_csv(datei)
    print(f" --> {len(df):,} Zeilen geladen\n")
    dfs.append(df)

master_df = pd.concat(dfs, ignore_index=True)
print(f"Alle Dateien zusammengefügt: {len(master_df):,} Zeilen\n")


print("erste 5 Zeilen")
print(master_df.head())


print("Spalten ({len(master_df.columns)}):")
print(master_df.columns.tolist())

print("Fehlende Weerte pro Spalte:")
print(master_df.isna().sum())
print()



df_numerisch = master_df.select_dtypes(include=[np.number])

print(f"Numerische Spalten gefunden: {df_numerisch.shape[1]}\n")
for spalte in df_numerisch.columns:
    print(f" - {spalte}")
print()

print("Korrelationsmatrix:")
korrelations_matrix = df_numerisch.corr()
print(korrelations_matrix)
print() 

print("Wie beinflussen die Wetterdaten die Solarproduktion?")

leistung_korr = korrelations_matrix["leistung_w"].sort_values(ascending=False)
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


