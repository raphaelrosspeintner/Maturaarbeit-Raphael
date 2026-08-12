import pandas as pd
from openpyxl import load_workbook
from openpyxl.worksheet.table import Table, TableStyleInfo

def ladesolar(pfad):
    df = pd.read_csv(pfad)

    if "state" in df.columns:
        zeit = pd.to_datetime(df["last_changed"], utc=True)
        zeit = zeit.dt.tz_convert('Europe/Zurich')
        leistung = df["state"]
    elif "power (Watt)" in df.columns:
        zeit = pd.to_datetime(df["time"])
        if zeit.dt.tz is None:
            zeit = zeit.dt.tz_localize('Europe/Zurich', ambiguous='NaT')
        leistung = df["power (Watt)"]
    elif "Leistung_Watt" in df.columns:
        df= pd.read_csv(pfad, names=["Sensor", "Leistung_Watt", "Uhrzeit"], skiprows=1)
        zeit = pd.to_datetime(df["Uhrzeit"], format="%Y-%m-%dT%H:%M:%S.%fZ")
        zeit = zeit.dt.tz_localize('UTC').dt.tz_convert('Europe/Zurich', ambiguous='NaT')
        leistung = df["Leistung_Watt"]
    else:
        raise ValueError("Die CSV-Datei enthält keine Spalten für Zeit und Leistung.")

    zeit = zeit.dt.tz_localize(None)
    out = pd.DataFrame({"Uhrzeit": zeit, "leistung_w": pd.to_numeric(leistung, errors='coerce')})
    return out.dropna(subset=["leistung_w"]).sort_values("Uhrzeit").reset_index(drop=True)

solar_a = ladesolar("Solarzellen Daten/Solardaten 1. Juni 25 - 31. Mai 26.csv")
solar_b = ladesolar("Solarzellen Daten/Solardaten 1. Mai 26 - 31. Juli 26.csv")
df_solar = pd.concat([solar_a, solar_b], ignore_index=True)
df_solar = df_solar.drop_duplicates(subset=["Uhrzeit"]).sort_values("Uhrzeit").reset_index(drop=True)


print("Solardaten geladen und zusammengeführt:")
print(f"Datei Juni 25 - Mai 26: {len(solar_a)} Zeilen, {solar_a['Uhrzeit'].min()} bis {solar_a['Uhrzeit'].max()}")
print(f"Datei Mai 26 - Juli 26: {len(solar_b)} Zeilen, {solar_b['Uhrzeit'].min()} bis {solar_b['Uhrzeit'].max()}")
duplikate = len(solar_a) + len(solar_b) - len(df_solar)
print(f"Nach Zusammenführen: {len(df_solar)} Zeilen (davon {duplikate} Duplikate entfernt)")
print(f"Gesamtzeitraum: {df_solar['Uhrzeit'].min()} bis {df_solar['Uhrzeit'].max()}\n")





df_solar["Zeitabstand_15min"] = df_solar["Uhrzeit"].dt.round('15min')
df_solar["Zeitabstand_Stunde"] = df_solar["Uhrzeit"].dt.floor('h')

Wetterdaten_15min = "Wetter Daten/Wetter Daten 15 min 1. Juni 25 - 31. Juli 26.csv"
df_wetter_15min = pd.read_csv(Wetterdaten_15min, skiprows=3, encoding="utf_8")
df_wetter_15min["time"] = pd.to_datetime(df_wetter_15min["time"])
df_wetter_15min["time"] = df_wetter_15min["time"].dt.tz_localize('Europe/Zurich', ambiguous='NaT', nonexistent='NaT')
df_wetter_15min["time"] = df_wetter_15min["time"].dt.tz_localize(None)
df_wetter_15min.columns = ["time", "temp_2m", "precipitation(mm)", "is_day", "direct_radiation", "diffuse_radiation", "wind_speed_10m"]

Wetterdaten_1h = "Wetter Daten/Wetter Daten 1h 1. Juni 25 - 31. Juli 26.csv"
df_wetter_hourly = pd.read_csv(Wetterdaten_1h, skiprows=3, encoding="utf_8")
df_wetter_hourly["time"] = pd.to_datetime(df_wetter_hourly["time"])
df_wetter_hourly["time"] = df_wetter_hourly["time"].dt.tz_localize('Europe/Zurich', ambiguous='NaT', nonexistent='NaT')
df_wetter_hourly["time"] = df_wetter_hourly["time"].dt.tz_localize(None)
df_wetter_hourly.columns = ["time", "gti", "cloud_cover_total", "cloud_cover_low", "cloud_cover_mid", "cloud_cover_high"]



nat_15min = df_wetter_15min["time"].isna().sum()
nat_hourly = df_wetter_hourly["time"].isna().sum()



print(f"Wetterdaten geladen:")
print(f"NaT-Werte (Zeitumstellung) in 15min-Wetter: {nat_15min}")
print(f"NaT-Werte (Zeitumstellung) in 1h-Wetter: {nat_hourly}\n")




df_halb = pd.merge(df_solar, df_wetter_15min, left_on="Zeitabstand_15min", right_on="time", how="inner")
master_df = pd.merge(df_halb, df_wetter_hourly, left_on="Zeitabstand_Stunde", right_on="time", how="inner")

print("Daten kombiniert:")
print(f"Solar-Datenpunkte vor Merge: {len(df_solar)}")
print(f"Nach Merge mit 15min-Wetter: {len(df_halb)}")
print(f"Nach Merge mit 1h-Wetter (Master-Tabelle): {len(master_df)}")
verlust = len(df_solar) - len(master_df)
verlust_prozent = verlust / len(df_solar) * 100
print(f"Verlorene Datenpunkte: {verlust} ({verlust_prozent:.1f}%)\n")

print("Letze 5 Zeilen der Master-Tabelle:")
kontroll_spalten = ["Uhrzeit", "leistung_w", "temp_2m", "precipitation(mm)", "direct_radiation", "diffuse_radiation", "wind_speed_10m", "gti", "cloud_cover_total", "cloud_cover_low", "cloud_cover_mid", "cloud_cover_high"]
print(master_df[kontroll_spalten].tail())


master_df = master_df.dropna(subset=["Uhrzeit"])
print(f"Master-Tabelle nach entfernen von NaT-Werten: {len(master_df)}\n")

for col in master_df.columns:
    if pd.api.types.is_datetime64_any_dtype(master_df[col]):
        if master_df[col].dt.tz is not None:
            master_df[col] = master_df[col].dt.tz_localize(None)

print("Statistische Übersicht der relevanten Spalten:")
statistik_spalten = ["leistung_w", "temp_2m", "precipitation(mm)", "direct_radiation", "diffuse_radiation", "wind_speed_10m", "gti", "cloud_cover_total", "cloud_cover_low", "cloud_cover_mid", "cloud_cover_high"]
print(master_df[statistik_spalten].describe())



print("Excel-Daeiten werden erstellt...")
chunk_size = 500000
total_rows = len(master_df)
num_chunks = (total_rows + chunk_size - 1) // chunk_size

print(f"Gesamtdatenpunkte: {total_rows:,}")
print(f"Chunk-Größe: {chunk_size:,} Zeilen pro Datei")
print(f"Anzahl der Dateien: {num_chunks}\n")

for i in range(num_chunks):
    start_idx = i * chunk_size
    end_idx = min((i + 1) * chunk_size, total_rows)
    chunk = master_df.iloc[start_idx:end_idx]

    filename = f"solar_und_wetter_kombiniert_part_{i + 1}.xlsx"

    with pd.ExcelWriter(filename, engine='openpyxl') as writer:
        chunk.to_excel(writer, index=False, sheet_name='Daten')

        workbook = writer.book
        worksheet = writer.sheets['Daten']

        worksheet.freeze_panes = "A2"

        for column in worksheet.columns:
            max_length = 0
            column_letter = column[0].column_letter
            for cell in column:
                try:
                    if len(str(cell.value)) > max_length:
                        max_length = len(cell.value)
                except:
                    pass
            adjusted_width = min(max_length + 2, 50)
            worksheet.column_dimensions[column_letter].width = adjusted_width

        from openpyxl.styles import Font, PatternFill, Alignment
        header_fill = PatternFill(start_color="4472C4", end_color="4472C4", fill_type="solid")
        header_font = Font(bold=True, color="FFFFFF")
        
        for cell in worksheet[1]:
            cell.fill = header_fill
            cell.font = header_font
            cell.alignment = Alignment(horizontal="center", vertical="center")


    zeit_min = chunk["Uhrzeit"].min()
    zeit_max = chunk["Uhrzeit"].max()

    print(f"Part {i + 1}: {len(chunk):,} Zeilen")
    print(f"  -->  {filename}")
    print(f"  -->  Zeitbereich: {zeit_min} bis {zeit_max}\n")

print(f"\n Alle {num_chunks} Excel-Dateien erflgreich erstellt")
print(f" Gesamtdaten erhalten: {sum(len(master_df.iloc[i*chunk_size:min((i+1)*chunk_size, total_rows)]) for i in range(num_chunks)):,} Datenpunkte")
