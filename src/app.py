import streamlit as st
import pandas as pd
from datetime import datetime
from zoneinfo import ZoneInfo
from solar_konfiguration import SOLAR_SKALIERUNG
from geraete import GERAETE, KONFLIKT_GRUPPEN
from planer import (erstelle_auftrag, plane, finde_fenster, solar_energie, zeit_text, MIN_SOLARANTEIL, abziehen, konflikte)
from prognose import hole_live_prognose
import math

def dauer_text(dauer_h):
    gesamt_min = int(round(dauer_h * 60))
    h, m = divmod(gesamt_min, 60)
    if h and m:
        return f"{h}h {m}min"
    if h:
        return f"{h}h"
    return f"{m}min"

def leistung_von(geraet, programm):
    info = GERAETE[geraet]
    p = info["programme"][programm]
    if info["typ"] == "fix":
        return p["kwh"] * 1000 / p["dauer_h"]
    return p["leistung_w"]


def konflikt_partner(geraet):
    partner = {geraet}
    for gruppe in KONFLIKT_GRUPPEN:
        if geraet in gruppe:
            partner |= set(gruppe)
    return partner

def schneide_fenster(fenster, belegt):
    ergebnis = []
    kollisionen = set()
    for s, e, _ in fenster:
        teile = [(s, e)]
        for b_g, b_s, b_e in belegt:
            neu = []
            for t_s, t_e in teile:
                if b_e <= t_s or b_s >= t_e:
                    neu.append((t_s, t_e))
                else:
                    kollisionen.add((b_g, b_s, b_e))
                    if t_s < b_s:
                        neu.append((t_s, b_s))
                    if b_e < t_e:
                        neu.append((b_e, t_e))
            teile = neu
        for t_s, t_e in teile:
            if t_e - t_s >= 0.5:
                ergebnis.append((t_s, t_e, t_e - t_s))
    ergebnis.sort(key=lambda w: w[0])
    return ergebnis, kollisionen

st.set_page_config(page_title="SmartHome Planer", layout="wide")
st.title("Solar-Planer für den Haushalt")
st.caption(f"Solarwerte und Prognose sind künstlich skaliert (Faktor {SOLAR_SKALIERUNG}); Geräteverbräuche bleiben reale Vergleichswerte.")

#----------Prognose laden------------
@st.cache_data(ttl=3600, show_spinner=False)
def lade_prognose(datum_schluessel):
    return hole_live_prognose(tage=2)

try:
    with st.spinner("Live-Solarprognose wird geladen …"):
        datum_schluessel = datetime.now(ZoneInfo("Europe/Zurich")).date().isoformat()
        prognose, fehlende_stunden = lade_prognose(datum_schluessel)
    if fehlende_stunden:
        st.warning(f"{fehlende_stunden} Prognosestunden fehlen und wurden mit 0 W ersetzt.")

except Exception as fehler:
    st.error(
        "Die Live-Prognose konnte nicht geladen werden. Prüfe die Internetverbindung - Details: " + str(fehler)
    )
    st.stop()


# ---------- Seitenleiste: Einstellungen ----------
st.sidebar.header("Einstellungen")
modus = st.sidebar.selectbox("Planungsmodus", ["solar", "frueh"])
modus_netz = st.sidebar.selectbox("Netz-Modus", ["wenig_netz", "alle_platz"])
jetzt = datetime.now(ZoneInfo("Europe/Zurich"))
aktuelle_stunde = jetzt.hour + jetzt.minute / 60
start_h = math.ceil(aktuelle_stunde * 6) / 6

st.sidebar.caption(f"Plan gilt ab {zeit_text(start_h)}.")
aktuelle_einstellungen = (modus, modus_netz, start_h)

# ---------- Auftragsliste im Session-State ----------
if "auftraege" not in st.session_state:
    st.session_state.auftraege = []
if "zaehler" not in st.session_state:
    st.session_state.zaehler = 0
if "fenster_geraete" not in st.session_state:
    st.session_state.fenster_geraete = []

# ---------- Formular: Gerät hinzufügen ----------
st.subheader("Gerät hinzufügen")
c1, c2, c3 = st.columns(3)
geraet = c1.selectbox("Gerät", list(GERAETE.keys()))
programm = c2.selectbox("Programm", list(GERAETE[geraet]["programme"].keys()))

hat_freie_dauer = GERAETE[geraet]["typ"] not in ("fix", "kurz")

fenster_suchen = False
if hat_freie_dauer:
    fenster_suchen = c3.checkbox("Fenster suchen (Dauer offen)")

dauer = None
if hat_freie_dauer and not fenster_suchen:
    h_text = c3.text_input("Dauer: Stunden", value="1")
    m_text = c3.text_input("Dauer: Minuten", value="0")
    try:
        std = int(h_text.strip() or 0)
        mi = int(m_text.strip() or 0)
    except ValueError:
        std, mi = 0, 0
    dauer = (std * 60 + mi) / 60

prio = "niedrig"
wunsch = None
if not fenster_suchen:
    c4, c5 = st.columns(2)
    prio = c4.selectbox("Priorität", ["hoch", "normal", "niedrig"], index=1)
    wunsch_an = c5.checkbox("Wunschzeit setzen")
    if wunsch_an:
        wunsch = c5.slider("Wunschzeit", 0, 47, 12, format_func=zeit_text)

beziehung = None
if geraet == "Trockner" and not fenster_suchen:
    waschmaschinen = [a for a in st.session_state.auftraege
                      if a["geraet"] == "Waschmaschine"]
    if waschmaschinen:
        nach_wasche = st.checkbox("Trockner trocknet gewaschene Wäsche")
        if nach_wasche:
            opt = {f"{a['id']} ({a['programm']})": a["id"] for a in waschmaschinen}
            wahl_w = st.selectbox("Welche Waschmaschine?", list(opt.keys()))
            beziehung = ("nach", opt[wahl_w])

# ---------- Verbrauchshinweis -----------
leistung_hint = leistung_von(geraet, programm)
if dauer is not None and dauer > 0:
    st.caption(f"Leistung: {leistung_hint:.0f} W, geschätzter Verbrauch: "
               f"{leistung_hint * dauer:.0f} Wh ({leistung_hint * dauer / 1000:.2f} kWh)")
elif GERAETE[geraet]["typ"] in ("fix", "kurz"):
    p_info = GERAETE[geraet]["programme"][programm]
    d_h = p_info["dauer_h"]
    st.caption(f"Leistung: {leistung_hint:.0f} W, Dauer: {dauer_text(d_h)}, "
               f"Verbrauch: {leistung_hint * d_h:.0f} Wh ({leistung_hint * d_h / 1000:.2f} kWh)")
else:
    st.caption(f"Leistung: {leistung_hint:.0f} W (Verbrauch hängt von der gewählten Zeit ab)")


#-------Gerät Hinzufügen-------
if st.button("Hinzufügen"):
    if dauer is not None and dauer > 48:
        st.error("Bitte eine Dauer kleiner als 48 Stunden eingeben.")
    elif dauer is not None and dauer <= 0:
        st.error("Bitte eine Dauer grösser als 0 Stunden eingeben.")
    elif fenster_suchen:
        st.session_state.zaehler += 1
        st.session_state.fenster_geraete.append({"id": f"{geraet}_{st.session_state.zaehler}", "geraet": geraet, "programm": programm})
        st.session_state.plan_fertig = False
    else:
        st.session_state.zaehler += 1
        a = erstelle_auftrag(geraet, programm, st.session_state.zaehler,
                             dauer_h=dauer, beziehung=beziehung,
                             prioritaet=prio, wunschzeit_h=wunsch)
        st.session_state.auftraege.append(a)
        st.session_state.plan_fertig = False


# ---------- Aktuelle Auftragsliste ----------
st.subheader("Geplante Geräte")
def plan_verwerfen():
    st.session_state.plan_fertig = False

if "plan_fertig" not in st.session_state:
    st.session_state.plan_fertig = False

if (
    st.session_state.plan_fertig
    and st.session_state.get("plan_einstellungen") != aktuelle_einstellungen
):
    st.session_state.plan_fertig = False
    st.info("Die Einstellungen wurden geändert. Bitte den Plan neu berechnen.")

zu_loeschen = None
for i, a in enumerate(st.session_state.auftraege):
    with st.expander(f"{a['geraet']}: {a['programm']} ({dauer_text(a['dauer_h'])}, Prio {a['prioritaet']})"):
        e1, e2, e3 = st.columns(3)
        neue_prio = e1.selectbox("Priorität", ["hoch", "normal", "niedrig"],
                                 index=["hoch", "normal", "niedrig"].index(a["prioritaet"]),
                                 key=f"prio_{a['id']}")
        wunsch_alt = a["wunschzeit_h"]
        wunsch_an_e = e2.checkbox("Wunschzeit", value=wunsch_alt is not None,
                                  key=f"wan_{a['id']}")
        neue_wunsch = None
        if wunsch_an_e:
            neue_wunsch = e2.slider("Wunschzeit", 0, 47,
                                    int(wunsch_alt) if wunsch_alt is not None else 12,
                                    format_func=zeit_text,
                                    key=f"wsl_{a['id']}")
        neue_dauer = a["dauer_h"]
        if GERAETE[a["geraet"]]["typ"] not in ("fix", "kurz"):
            gesamt_min = min(max(int(round(a["dauer_h"] * 60)), 0), 48 * 60)
            std_alt, min_alt = divmod(gesamt_min, 60)
            std_alt = min(max(int(std_alt), 0), 48)
            min_alt = min(max(int(min_alt), 0), 59)
            if std_alt == 48:
                min_alt = 0

            std_key = f"dh_{a['id']}"
            min_key = f"dm_{a['id']}"
            if std_key in st.session_state:
                st.session_state[std_key] = min(max(int(st.session_state[std_key]), 0), 48)
            d1 = e3.number_input("Std", min_value=0, max_value=48, value=std_alt, key=std_key)

            min_max = 0 if d1 == 48 else 59
            if min_key in st.session_state:
                st.session_state[min_key] = min(max(int(st.session_state[min_key]), 0), min_max)
            min_value = 0 if d1 == 48 else min_alt
            d2 = e3.number_input("Min", min_value=0, max_value=min_max,
                         value=min_value, key=min_key)
            neue_dauer = (d1 * 60 + d2) / 60

        if (neue_prio != a["prioritaet"] or neue_wunsch != a["wunschzeit_h"]
                or abs(neue_dauer - a["dauer_h"]) > 1e-9):
            if neue_dauer > 0:
                a["prioritaet"] = neue_prio
                a["wunschzeit_h"] = neue_wunsch
                a["dauer_h"] = neue_dauer
                plan_verwerfen()
                st.rerun()

        if st.button("Entfernen", key=f"del_{a['id']}"):
            zu_loeschen = i

if zu_loeschen is not None:
    id_zu_loeschen = st.session_state.auftraege[zu_loeschen]["id"]
    st.session_state.auftraege.pop(zu_loeschen)

    for auftrag in st.session_state.auftraege:
        bez = auftrag.get("beziehung")
        if bez and bez[1] == id_zu_loeschen:
            auftrag["beziehung"] = None
    plan_verwerfen()
    st.rerun()

zu_loeschen_f = None
for i, f in enumerate(st.session_state.fenster_geraete):
    c_x, c_y = st.columns([4, 1])
    c_x.write(f"Fenster gesucht für: {f['geraet']} ({f['programm']})")
    if c_y.button("Entfernen", key=f"delf_{f['id']}"):
        zu_loeschen_f = i
if zu_loeschen_f is not None:
    st.session_state.fenster_geraete.pop(zu_loeschen_f)
    plan_verwerfen()
    st.rerun()

if not st.session_state.auftraege and not st.session_state.fenster_geraete:
    st.info("Noch keine Geräte hinzugefügt.")
else:
    if st.button("Liste leeren"):
        st.session_state.auftraege = []
        st.session_state.fenster_geraete = []
        plan_verwerfen()
        st.rerun()


# ---------- Planung ----------

if (st.session_state.auftraege or st.session_state.fenster_geraete) and st.button("Plan berechnen"):
    planer, ohne, rest = plane(st.session_state.auftraege, prognose,
                               aktuelle_stunde=start_h, modus=modus,
                               modus_netz=modus_netz)
    st.session_state.planer = planer
    st.session_state.ohne = ohne
    st.session_state.rest = rest
    st.session_state.plan_fertig = True
    st.session_state.plan_einstellungen = aktuelle_einstellungen

if st.session_state.plan_fertig:
    planer = st.session_state.planer
    ohne = st.session_state.ohne
    rest = list(st.session_state.rest)
    schwelle = MIN_SOLARANTEIL if modus_netz == "wenig_netz" else 0.3

    # ---------- Zeitfenster wählen ----------
    gewaehlt = []
    if st.session_state.fenster_geraete:
        st.subheader("Vorgeschlagene Zeitfenster")

        belegt_plan = {
            f"fix_{aid}": eintrag
            for aid, eintrag in planer.items()
            if eintrag["start_h"] is not None
        }

        for f in st.session_state.fenster_geraete:
            leistung = leistung_von(f["geraet"], f["programm"])
            fenster = finde_fenster(leistung, rest, ab_stunde=start_h,
                                    min_solaranteil=schwelle)
            
            st.write(f"**{f['geraet']}** ({f['programm']}, {leistung:.0f} W)")

            if not fenster:
                st.write("Kein passendes Fenster mehr frei.")
                continue

            optionen = [f"{zeit_text(s)} bis {zeit_text(e)} (bis zu {dauer_text(d)})"
                        for s, e, d in fenster]
            wahl = st.radio("Fenster wählen", optionen, key=f"wahl_{f['id']}")
            s, e, _ = fenster[optionen.index(wahl)]

            c_a, c_b = st.columns(2)
            von_start = math.ceil(s * 2 - 1e-9)
            bis_ende = math.floor(e * 2 + 1e-9)
            von_optionen = [x / 2 for x in range(von_start, bis_ende)]
            if not von_optionen:
                st.write("Kein auswählbarer halbstündiger Start innerhalb dieses Fensters.")
                continue

            von = c_a.select_slider("Von", options=von_optionen,
                                    value=von_optionen[0],
                                    format_func=zeit_text,
                                    key=f"von_{f['id']}_{s}")
            bis_optionen = [x / 2 for x in range(int(von * 2) + 1, bis_ende + 1)]
            bis = c_b.select_slider("Bis", options=bis_optionen,
                                    value=bis_optionen[min(1, len(bis_optionen) - 1)],
                                    format_func=zeit_text,
                                    key=f"bis_{f['id']}_{s}")

            kandidat = {"geraet": f["geraet"], "programm": f["programm"], "dauer_h": bis - von}

            if konflikte(kandidat, von, belegt_plan):
                st.warning(
                    "Dieser Zeitraum überschneidet sich mit einem anderen "
                    "Auftrag oder überschreitet die Gerätekapa­zität. "
                    "Bitte wähle einen anderen Zeitraum."
                )
                continue

            gesamt_wh = leistung * (bis - von)
            solar_wh = solar_energie(von, leistung, bis - von, rest)
            abziehen(rest, von, leistung, bis - von)
            gewaehlt.append((f["geraet"], f["programm"], von, bis, solar_wh, gesamt_wh - solar_wh))
            belegt_plan[f["id"]] = {
                "geraet": f["geraet"],
                "programm": f["programm"],
                "start_h": von,
                "ende_h": bis,
            }

    # ---------- Ergebnis ----------
    zeilen = []
    for aid, e in sorted(planer.items(), key=lambda x: (x[1]["start_h"] is None, x[1]["start_h"] or 0)):
        if e["start_h"] is None:
            continue
        zeilen.append({"Gerät": e["geraet"], "Programm": e["programm"],
                       "Start": zeit_text(e["start_h"]),
                       "Ende": zeit_text(e["ende_h"]),
                       "Dauer": dauer_text(e["ende_h"] - e["start_h"]),
                       "Solar (Wh, skaliert)": e["solar_wh"],
                       "Netz (Wh)": e["netz_wh"],
                       "Solar %": e["solaranteil"] * 100,
                       "_start": e["start_h"]})
    for g, p, von, bis, solar_wh, netz_wh in gewaehlt:
        gesamt = solar_wh + netz_wh
        zeilen.append({"Gerät": g, "Programm": p,
                       "Start": zeit_text(von), "Ende": zeit_text(bis),
                       "Dauer": dauer_text(bis - von),
                       "Solar (Wh, skaliert)": solar_wh,
                       "Netz (Wh)": netz_wh, 
                       "Solar %": solar_wh / gesamt * 100 if gesamt > 0 else 0,
                       "_start": von})
    zeilen.sort(key=lambda z: z["_start"])

    st.subheader("Ergebnis")
    if zeilen:
        df = pd.DataFrame(zeilen).drop(columns=["_start"])
        st.dataframe(df.style.format({"Solar (Wh, skaliert)": "{:,.0f}", "Netz (Wh)": "{:,.0f}", "Solar %": "{:.0f}%"}))
        st.metric("Solar gesamt (Wh, skaliert)", int(round(df["Solar (Wh, skaliert)"].sum())))
        st.metric("Netz gesamt (Wh)", int(round(df["Netz (Wh)"].sum())))

    if ohne:
        st.warning("Kein Platz im Plan: " + ", ".join(f"{aid.rsplit('_', 1)[0]} ({g})" for aid, g in ohne))

    st.subheader("Prognose und verbleibende Solarleistung")
    heute = pd.Timestamp.now(tz="Europe/Zurich").normalize().tz_localize(None)
    zeiten = pd.date_range(start=heute, periods=len(prognose), freq="h")
    tabelle = pd.DataFrame({"Prognose (W, skaliert)": list(prognose), "Rest (W, skaliert)": list(rest)}, index=zeiten)
    st.line_chart(tabelle)

    #    python -m streamlit run src/app.py
    #    taskkill /F /IM python.exe