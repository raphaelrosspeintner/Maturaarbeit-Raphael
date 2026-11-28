import streamlit as st
import pandas as pd

from geraete import GERAETE
from planer import (erstelle_auftrag, plane, finde_fenster, zeit_text, MIN_SOLARANTEIL)

st.set_page_config(page_title="SmartHome Planer", layout="wide")
st.title("Solar-Planer für den Haushalt")

# ---------- Prognose (vorerst erfunden) ----------
prognose = ([0]*6 + [200, 600, 1200, 2000, 2800, 3200, 3400, 3200, 2800,
                     2000, 1200, 600, 200] + [0]*5
            + [0]*6 + [300, 900, 1800, 2800, 3600, 4000, 4200, 4000, 3600,
                       2800, 1800, 900, 300] + [0]*5)

# ---------- Seitenleiste: Einstellungen ----------
st.sidebar.header("Einstellungen")
modus = st.sidebar.selectbox("Planungsmodus", ["frueh", "solar"])
modus_netz = st.sidebar.selectbox("Netz-Modus", ["alle_platz", "wenig_netz"])
start_h = st.sidebar.slider("Aktuelle Stunde", 0, 23, 8)

# ---------- Auftragsliste im Session-State ----------
if "auftraege" not in st.session_state:
    st.session_state.auftraege = []
if "zaehler" not in st.session_state:
    st.session_state.zaehler = 0

# ---------- Formular: Gerät hinzufügen ----------
st.subheader("Gerät hinzufügen")
c1, c2, c3 = st.columns(3)
geraet = c1.selectbox("Gerät", list(GERAETE.keys()))
programm = c2.selectbox("Programm", list(GERAETE[geraet]["programme"].keys()))

dauer = None
if GERAETE[geraet]["typ"] not in ("fix", "kurz"):
    dauer = c3.number_input("Dauer (h)", 0.5, 12.0, 1.0, 0.5)

c4, c5 = st.columns(2)
prio = c4.selectbox("Priorität", ["hoch", "normal", "niedrig"], index=1)
wunsch_an = c5.checkbox("Wunschzeit setzen")
wunsch = None
if wunsch_an:
    wunsch = c5.slider("Wunschzeit (Stunde)", 0, 23, 12)

if st.button("Hinzufügen"):
    st.session_state.zaehler += 1
    a = erstelle_auftrag(geraet, programm, st.session_state.zaehler, dauer_h=dauer, prioritaet=prio, wunschzeit_h=wunsch)
    st.session_state.auftraege.append(a)

# ---------- Aktuelle Auftragsliste ----------
st.subheader("Geplante Geräte")
if st.session_state.auftraege:
    st.table(pd.DataFrame([
        {"ID": a["id"], "Programm": a["programm"], "Dauer (h)": a["dauer_h"],
         "Priorität": a["prioritaet"], "Wunschzeit": a["wunschzeit_h"]}
        for a in st.session_state.auftraege]))
    if st.button("Liste leeren"):
        st.session_state.auftraege = []
        st.rerun()
else:
    st.info("Noch keine Geräte hinzugefügt.")

# ---------- Planung ----------
if st.session_state.auftraege and st.button("Plan berechnen"):
    planer, ohne, rest = plane(st.session_state.auftraege, prognose,
                             aktuelle_stunde=start_h, modus=modus,
                             modus_netz=modus_netz)

    zeilen = []
    for aid, e in planer.items():
        if e["start_h"] is None:
            continue
        zeilen.append({"Gerät": aid, "Programm": e["programm"],
                       "Start": zeit_text(e["start_h"]),
                       "Ende": zeit_text(e["ende_h"]),
                       "Solar (Wh)": round(e["solar_wh"]),
                       "Netz (Wh)": round(e["netz_wh"]),
                       "Solar %": round(e["solaranteil"] * 100)})
    st.subheader("Ergebnis")
    if zeilen:
        df = pd.DataFrame(zeilen)
        st.dataframe(df, use_container_width=True)
        st.metric("Solar gesamt (Wh)", int(df["Solar (Wh)"].sum()))
        st.metric("Netz gesamt (Wh)", int(df["Netz (Wh)"].sum()))

    if ohne:
        st.warning("Kein Platz im Plan: " + ", ".join(f"{aid} ({g})" for aid, g in ohne))

    st.subheader("Prognose und verbleibende Solarleistung")
    st.line_chart(pd.DataFrame({"Prognose": prognose, "Rest": rest}))

    schwelle = MIN_SOLARANTEIL if modus_netz == "wenig_netz" else 0.3
    st.subheader("Kochfenster Grosses Feld (2200 W)")
    fenster = finde_fenster(2200, rest, ab_stunde=start_h, min_solaranteil=schwelle)
    if fenster:
        for s, e, d in fenster[:3]:
            st.write(f"{zeit_text(s)} bis {zeit_text(e)} ({d} h)")
    else:
        st.write("Kein passendes Fenster gefunden.")