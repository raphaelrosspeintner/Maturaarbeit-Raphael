import pandas as pd


dateien = ["solar_und_wetter_kombiniert_part_1.csv", "solar_und_wetter_kombiniert_part_2.csv", "solar_und_wetter_kombiniert_part_3.csv"]
dateien.sort()

print(f"Gefundene Dateien: {dateien}\n")

dfs=[]
for datei in dateien:
    print(f"Lade Datei: {datei}")
    if datei.endswith(".csv"):
        df = pd.read_csv(datei)
    else:
        df = pd.read_excel(datei)
    print(f"-->{len(df):,} Zeilen")
    dfs.append(df)

master_df = pd.concat(dfs, ignore_index=True)
print(f"Alle Dateien zusammengefügt")
print(f" Gesamt: {len(master_df):,} Zeilen\n")


print("erste 5 Zeilen")
print(master_df.head())


print("Spaltenübersicht")
print(master_df.columns.tolist())   
