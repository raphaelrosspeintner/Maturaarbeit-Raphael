import pandas as pd
import matplotlib.pyplot as plt

GRENZE_W = 300
GLAETTUNG_TAGE = 7

PFADE = [
    "Solarzellen Daten/Solardaten 1. Juni 25 - 31. Mai 26.csv",
    "Solarzellen Daten/Solardaten 1. Mai 26 - 31. Juli 26.csv",
    "Solarzellen Daten/Solardaten 1. Nov 25 - 31. Okt 26.csv",
]

def ladesolar(pfad):
    df = pd.read_csv(pfad, usecols=["time", "power (Watt)"])
    df.columns = ["Uhrzeit", "leistung_w"]
    df["Uhrzeit"] = pd.to_datetime(df["Uhrzeit"], format="mixed").dt.floor("h")
    df["leistung_w"] = pd.to_numeric(df["leistung_w"], errors="coerce")
    return df.dropna().groupby("Uhrzeit")["leistung_w"].median().reset_index()

df = pd.concat([ladesolar(p) for p in PFADE], ignore_index=True)
df = df.drop_duplicates(subset="Uhrzeit").sort_values("Uhrzeit")
df = df[df["leistung_w"].between(0, GRENZE_W)]

tag = df[df["leistung_w"] > 0].set_index("Uhrzeit")["leistung_w"].resample("D").max().dropna()
glatt = tag.rolling(GLAETTUNG_TAGE, center=True).median()

fig, ax = plt.subplots(figsize=(14, 6))
ax.plot(tag, alpha=0.3, label="Tagesmaximum")
ax.plot(glatt, linewidth=2, label=f"{GLAETTUNG_TAGE}-Tage-Median")
ax.set(title="Maximale Stundenleistung pro Tag", xlabel="Datum", ylabel="Leistung [W]")
ax.grid(True, alpha=0.3)
ax.legend()
plt.tight_layout()
plt.savefig("tagesmaxima.png", dpi=150)
plt.show()