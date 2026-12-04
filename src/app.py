import streamlit as st
import pandas as pd
from datetime import datetime, timedelta
from zoneinfo import ZoneInfo
from solar_konfiguration import SOLAR_SKALIERUNG
from geraete import GERAETE, KONFLIKT_GRUPPEN
from planer import (erstelle_auftrag, plane, finde_fenster, solar_energie, zeit_text, MIN_SOLARANTEIL, abziehen, konflikte)
from prognose import hole_live_prognose
import math
import altair as alt
from plan_speicher import lade_zustand, speichere_zustand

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


st.set_page_config(page_title="SmartHome Planer", layout="wide")
st.title("Solar-Planer für den Haushalt")
st.caption(f"Solarwerte und Prognose sind künstlich skaliert (Faktor {SOLAR_SKALIERUNG}); Geräteverbräuche bleiben reale Vergleichswerte.")

# ---------- Auftragsliste und gespeicherter Plan ----------
if "persistenz_geladen" not in st.session_state:
    gespeicherter_zustand = lade_zustand()

    st.session_state.auftraege = gespeicherter_zustand["auftraege"]
    st.session_state.fenster_geraete = gespeicherter_zustand["fenster_geraete"]
    st.session_state.geplanter_plan = gespeicherter_zustand["geplanter_plan"]
    st.session_state.modus = gespeicherter_zustand["modus"]
    st.session_state.modus_netz = gespeicherter_zustand["modus_netz"]
    st.session_state.persistenz_geladen = True
    st.session_state.plan_fertig = False

if "zaehler" not in st.session_state:
    ids = [
        a.get("id", "")
        for a in (
            st.session_state.auftraege
            + st.session_state.fenster_geraete
        )
    ]

    nummern = []
    for aid in ids:
        try:
            nummern.append(int(aid.rsplit("_", 1)[1]))
        except (IndexError, ValueError):
            pass

    st.session_state.zaehler = max(nummern, default=0)

if "offener_expander_id" not in st.session_state:
    st.session_state.offener_expander_id = None


def speichere_app_zustand():
    speichere_zustand({
        "auftraege": st.session_state.get("auftraege", []),
        "fenster_geraete": st.session_state.get("fenster_geraete", []),
        "geplanter_plan": st.session_state.get("geplanter_plan", []),
        "modus": st.session_state.get("modus", "solar"),
        "modus_netz": st.session_state.get("modus_netz", "wenig_netz"),
    })


#----------Prognose laden------------
zone = ZoneInfo("Europe/Zurich")
jetzt = datetime.now(zone)

# Nächster 10-Minuten-Zeitpunkt
tag_start = jetzt.replace(hour=0, minute=0, second=0, microsecond=0)
schritt = math.ceil((jetzt - tag_start).total_seconds() / 600 - 1e-12)
horizont_start = tag_start + timedelta(minutes=schritt * 10)

# Die Prognosedaten bleiben am vollen Stundenraster ausgerichtet.
prognose_start = horizont_start.replace(minute=0, second=0, microsecond=0)

# Stundenposition des Planstarts innerhalb des Prognoserasters, z. B. 0.333 für :20.
start_h = (horizont_start - prognose_start).total_seconds() / 3600

def zeit_im_horizont(stunde):
    zeitpunkt = prognose_start + timedelta(hours=float(stunde))
    return zeitpunkt.strftime("%a %d.%m. %H:%M")

@st.cache_data(ttl=3600, show_spinner=False)
def lade_prognose(datum_schluessel):
    return hole_live_prognose(tage=3)

try:
    with st.spinner("Live-Solarprognose wird geladen …"):
        datum_schluessel = jetzt.date().isoformat()
        prognose_roh, fehlende_stunden = lade_prognose(datum_schluessel)

    # Quelldaten beginnen heute um 00:00 und sind auf volle Stunden ausgerichtet.
    prognose_start = horizont_start.replace(minute=0, second=0, microsecond=0)

    mitternacht = jetzt.replace(hour=0, minute=0, second=0, microsecond=0)
    offset = int((prognose_start - mitternacht).total_seconds() // 3600)

    # Bei einem Start innerhalb einer Stunde brauchen wir 49 Werte,
    # sonst genügen 48.
    anzahl_werte = 48 + (1 if start_h > 1e-9 else 0)
    rohwerte = list(prognose_roh[offset:offset + anzahl_werte])

    rohwerte = (
        pd.to_numeric(pd.Series(rohwerte), errors="coerce")
        .replace([float("inf"), float("-inf")], 0)
        .fillna(0)
        .clip(lower=0)
        .tolist()
    )

    if len(rohwerte) < anzahl_werte:
        fehlend = anzahl_werte - len(rohwerte)
        rohwerte.extend([0.0] * fehlend)
        st.warning(
            f"Die Prognose enthält nicht genug Stunden. "
            f"{fehlend} fehlende Werte wurden mit 0 W ergänzt."
        )

    prognose = rohwerte

    if fehlende_stunden:
        st.warning(
            f"{fehlende_stunden} Prognosestunden fehlen und wurden mit 0 W ersetzt."
        )

except Exception as fehler:
    st.error(
        "Die Live-Prognose konnte nicht geladen werden. Prüfe die Internetverbindung - Details: " + str(fehler)
    )
    st.stop()


# ---------- Seitenleiste: Einstellungen ----------
st.sidebar.header("Einstellungen")
modus_anzeigen = {
    "solar": "Solarstrom bevorzugen",
    "frueh": "Frühstmöglicher Start",
}
modus_werte = list(modus_anzeigen)
modus_start = st.session_state.get("modus", "solar")
if modus_start not in modus_werte:
    modus_start = "solar"

modus = st.sidebar.selectbox(
    "Planungsmodus",
    options=modus_werte,
    index=modus_werte.index(modus_start),
    format_func=modus_anzeigen.get,
    key="modus",
)

netz_anzeigen = {
    "wenig_netz": "Netzstrom minimieren",
    "alle_platz": "Netzstrom zulassen",
}
netz_werte = list(netz_anzeigen)
netz_start = st.session_state.get("modus_netz", "wenig_netz")
if netz_start not in netz_werte:
    netz_start = "wenig_netz"

modus_netz = st.sidebar.selectbox(
    "Netz-Modus",
    options=netz_werte,
    index=netz_werte.index(netz_start),
    format_func=netz_anzeigen.get,
    key="modus_netz",
)

st.sidebar.caption(f"Plan gilt ab {horizont_start.strftime('%d.%m.%Y %H:%M')}.")
aktuelle_einstellungen = (modus, modus_netz, start_h)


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

prio = "normal"
wunsch = None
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

if beziehung:
    vorgaenger = next(a for a in st.session_state.auftraege if a["id"] == beziehung[1])
    prio = vorgaenger.get("prioritaet", "normal")
    st.caption(f"Priorität wird von der Waschmaschine übernommen ({prio}); Trockner startet direkt danach.")
elif fenster_suchen:
    prio = st.selectbox(
        "Priorität",
        ["hoch", "normal", "niedrig"],
        index=1,
        key="prio_fenster_neu",
    )
else:
    c4, c5 = st.columns(2)
    prio = c4.selectbox("Priorität", ["hoch", "normal", "niedrig"], index=1)
    wunsch_an = c5.checkbox("Wunschzeit setzen")
    if wunsch_an:
        wunsch = c5.select_slider(
            "Wunschzeit",
            options=list(range(48)),
            value=12,
            format_func=zeit_im_horizont,
        )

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
        st.session_state.fenster_geraete.append({
            "id": f"{geraet}_{st.session_state.zaehler}",
            "geraet": geraet,
            "programm": programm, 
            "dauer_h": 1.0, 
            "prioritaet": prio, 
            "wunschzeit_h": None,
            })
        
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

gespeicherter_plan = st.session_state.get("geplanter_plan", [])

if gespeicherter_plan:
    st.subheader("Gespeicherter Zeitplan")

    plan_df = pd.DataFrame(gespeicherter_plan)
    plan_df["Start"] = (
        pd.to_datetime(plan_df["start_at"], utc=True)
        .dt.tz_convert("Europe/Zurich")
        .dt.strftime("%a %d.%m. %H:%M")
    )
    plan_df["Ende"] = (
        pd.to_datetime(plan_df["end_at"], utc=True)
        .dt.tz_convert("Europe/Zurich")
        .dt.strftime("%a %d.%m. %H:%M")
    )

    st.dataframe(
        plan_df[["geraet", "programm", "Start", "Ende"]].rename(
            columns={
                "geraet": "Gerät",
                "programm": "Programm",
            }
        ),
        hide_index=True,
        use_container_width=True,
    )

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
ungueltige_dauer = False
zu_fenster = None

for i, a in enumerate(st.session_state.auftraege):
    expander_col, x_col = st.columns([0.96, 0.04], vertical_alignment="top")
    beziehungs_text = ""
    if a.get("beziehung") and a["beziehung"][0] == "nach":
        vorgaenger = next((x for x in st.session_state.auftraege
                           if x["id"] == a["beziehung"][1]), None)
        if vorgaenger:
            beziehungs_text = f" · nach {vorgaenger['geraet']}"
            a["prioritaet"] = vorgaenger.get("prioritaet", "normal")
            a["wunschzeit_h"] = None

    with expander_col.expander(
        f"{a['geraet']}: {a['programm']} "
        f"({dauer_text(a['dauer_h'])}, Prio {a['prioritaet']}){beziehungs_text}",
        expanded=st.session_state.get("offener_expander_id") == a["id"],
    ):

        e1, e2, e3 = st.columns(3)
        beziehung = a.get("beziehung")
        if beziehung and beziehung[0] == "nach":
            vorgaenger = next((x for x in st.session_state.auftraege
                               if x["id"] == beziehung[1]), None)
            if vorgaenger:
                neue_prio = vorgaenger.get("prioritaet", "normal")
                neue_wunsch = None
                st.info(f"Trocknet Wäsche von {vorgaenger['geraet']} ({vorgaenger['programm']}); "
                        f"Start direkt nach Ende. Priorität: {neue_prio}.")
            else:
                a["beziehung"] = None
                beziehung = None
                neue_prio = a["prioritaet"]
                neue_wunsch = a.get("wunschzeit_h")
        else:
            neue_prio = e1.selectbox("Priorität", ["hoch", "normal", "niedrig"],
                                     index=["hoch", "normal", "niedrig"].index(a["prioritaet"]),
                                     key=f"prio_{a['id']}")
            wunsch_alt = a["wunschzeit_h"]
            wunsch_an_e = e2.checkbox("Wunschzeit", value=wunsch_alt is not None,
                                      key=f"wan_{a['id']}")
            neue_wunsch = None
            if wunsch_an_e:
                neue_wunsch = e2.select_slider("Wunschzeit", options=list(range(48)),
                                               value=int(wunsch_alt) if wunsch_alt is not None else 12,
                                               format_func=zeit_im_horizont,
                                               key=f"wsl_{a['id']}")
        if a.get("beziehung") and a["beziehung"][0] == "nach":
            vorgaenger = next((x for x in st.session_state.auftraege
                               if x["id"] == a["beziehung"][1]), None)
            if vorgaenger:
                st.caption(f"Abhängigkeit: nach {vorgaenger['geraet']} – {vorgaenger['programm']}")
            if st.button("Abhängigkeit entfernen", key=f"entferne_beziehung_{a['id']}"):
                a["beziehung"] = None
                st.session_state.geplanter_plan = [
                    eintrag for eintrag in st.session_state.get("geplanter_plan", [])
                    if eintrag.get("id") != a["id"]
                ]
                plan_verwerfen()
                speichere_app_zustand()
                st.rerun()

        neue_dauer = a["dauer_h"]
        if GERAETE[a["geraet"]]["typ"] not in ("fix", "kurz"):
            fenster_suchen_e = st.checkbox(
                "Fenster suchen (Dauer offen)",
                key=f"fenster_edit_{a['id']}",
            )
            if fenster_suchen_e:
                zu_fenster = i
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
            if neue_dauer <= 0:
                ungueltige_dauer = True
                plan_verwerfen()
                st.error("Bitte eine Dauer grösser als 0 Minuten eingeben.")
            else:
                a["prioritaet"] = neue_prio
                a["wunschzeit_h"] = neue_wunsch
                a["dauer_h"] = neue_dauer
                for abhaengiger in st.session_state.auftraege:
                    bez = abhaengiger.get("beziehung")
                    if bez and bez[0] == "nach" and bez[1] == a["id"]:
                        abhaengiger["prioritaet"] = neue_prio
                        abhaengiger["wunschzeit_h"] = None
                plan_verwerfen()
                speichere_app_zustand()
                st.rerun()

    with x_col:
        if st.button("✕", key=f"x_auftrag_{a['id']}", help="Gerät entfernen"):
            zu_loeschen = i

if zu_fenster is not None:
    a = st.session_state.auftraege.pop(zu_fenster)
    st.session_state.fenster_geraete.append({
        "id": a["id"],
        "geraet": a["geraet"],
        "programm": a["programm"],
        "dauer_h": a["dauer_h"],
        "prioritaet": a["prioritaet"],
        "wunschzeit_h": a["wunschzeit_h"],
    })
    plan_verwerfen()
    st.session_state.offener_expander_id = a["id"]
    speichere_app_zustand()
    st.rerun()

if zu_loeschen is not None:
    id_zu_loeschen = st.session_state.auftraege[zu_loeschen]["id"]
    st.session_state.auftraege.pop(zu_loeschen)
    st.session_state.geplanter_plan = [
        eintrag
        for eintrag in st.session_state.get("geplanter_plan", [])
        if eintrag.get("id") != id_zu_loeschen
    ]

    for auftrag in st.session_state.auftraege:
        bez = auftrag.get("beziehung")
        if bez and bez[1] == id_zu_loeschen:
            auftrag["beziehung"] = None
    plan_verwerfen()
    speichere_app_zustand()
    st.rerun()

zu_loeschen_f = None
zu_fest = None

for i, f in enumerate(st.session_state.fenster_geraete):
    expander_col, x_col = st.columns([0.96, 0.04], vertical_alignment="top")

    with expander_col.expander(
        f"{f['geraet']}: {f['programm']} (Fenster suchen)",
        expanded=st.session_state.get("offener_expander_id") == f["id"],
    ):

        fenster_aktiv = st.checkbox(
            "Fenster suchen (Dauer offen)",
            value=True,
            key=f"fenster_mode_{f['id']}",
        )

        if not fenster_aktiv:
            zu_fest = i

        with x_col:
            if st.button("✕", key=f"x_fenster_{f['id']}", help="Fenster entfernen"):
                zu_loeschen_f = i

if zu_fest is not None:
    f = st.session_state.fenster_geraete.pop(zu_fest)
    nummer = int(f["id"].rsplit("_", 1)[1])

    a = erstelle_auftrag(
        f["geraet"],
        f["programm"],
        nummer,
        dauer_h=f.get("dauer_h", 1.0),
        prioritaet=f.get("prioritaet", "normal"),
        wunschzeit_h=f.get("wunschzeit_h"),
    )
    st.session_state.auftraege.append(a)
    plan_verwerfen()
    st.session_state.offener_expander_id = f["id"]
    speichere_app_zustand()
    st.rerun()

if zu_loeschen_f is not None:
    geloeschtes_fenster = st.session_state.fenster_geraete.pop(zu_loeschen_f)
    id_zu_loeschen = geloeschtes_fenster["id"]

    st.session_state.geplanter_plan = [
        eintrag
        for eintrag in st.session_state.get("geplanter_plan", [])
        if eintrag.get("id") != id_zu_loeschen
    ]

    plan_verwerfen()
    speichere_app_zustand()
    st.rerun()


# ---------- Planung ----------

if (st.session_state.auftraege or st.session_state.fenster_geraete) and st.button("Plan berechnen", disabled=ungueltige_dauer):
    planer, ohne, rest = plane(st.session_state.auftraege, prognose,
                               aktuelle_stunde=start_h, modus=modus,
                               modus_netz=modus_netz, horizont_ende=start_h + 48)
    st.session_state.planer = planer
    st.session_state.ohne = ohne
    st.session_state.rest = rest
    st.session_state.plan_fertig = True
    st.session_state.plan_einstellungen = aktuelle_einstellungen

if st.session_state.plan_fertig:
    planer = st.session_state.planer
    ohne = st.session_state.ohne
    rest = st.session_state.rest.copy()
    schwelle = MIN_SOLARANTEIL if modus_netz == "wenig_netz" else 0.3

    # ---------- Zeitfenster wählen ----------
    gewaehlt = []
    gewaehlt_persistiert = []

    if st.session_state.fenster_geraete:
        st.subheader("Automatisch zugeteilte Zeitfenster")

        # Bereits durch plane() eingeplante Geräte als belegt übernehmen.
        belegt_plan = {
            f"fix_{aid}": eintrag
            for aid, eintrag in planer.items()
            if eintrag["start_h"] is not None
        }

        prioritaet_rang = {"hoch": 0, "normal": 1, "niedrig": 2}

        # Hohe Priorität zuerst; bei gleicher Priorität kürzere Dauer zuerst.
        fenster_sortiert = sorted(
            st.session_state.fenster_geraete,
            key=lambda f: (
                prioritaet_rang.get(f.get("prioritaet", "normal"), 1),
                f.get("dauer_h", 1.0),
                f["id"],
            ),
        )

        for f in fenster_sortiert:
            leistung = leistung_von(f["geraet"], f["programm"])
            ziel_dauer = float(f.get("dauer_h", 1.0))

            fenster = finde_fenster(
                leistung,
                rest,
                ab_stunde=start_h,
                min_solaranteil=schwelle,
            )

            plan_ende = start_h + 48
            fenster = [
                (s, min(e, plan_ende), min(d, plan_ende - s))
                for s, e, d in fenster
                if s < plan_ende
            ]

            # Alle konfliktfreien halbstündigen Startmöglichkeiten sammeln.
            kandidaten_fenster = []

            for s, e, _ in fenster:
                # Die gewünschte Dauer wird bei Bedarf auf das verfügbare
                # Fenster gekürzt. Geplant wird in 30-Minuten-Schritten.
                verfuegbare_dauer = math.floor((e - s) * 2 + 1e-9) / 2
                dauer = min(ziel_dauer, verfuegbare_dauer)
                dauer = math.floor(dauer * 2 + 1e-9) / 2

                if dauer < 0.5:
                    continue

                erster_start = math.ceil(s * 2 - 1e-9)
                letzter_start = math.floor((e - dauer) * 2 + 1e-9)

                for schritt in range(erster_start, letzter_start + 1):
                    von = schritt / 2

                    kandidat = {
                        "geraet": f["geraet"],
                        "programm": f["programm"],
                        "dauer_h": dauer,
                    }

                    # Überlappende Zeitfenster gar nicht erst anbieten.
                    if konflikte(kandidat, von, belegt_plan):
                        continue

                    solar_wh = solar_energie(von, leistung, dauer, rest)
                    gesamt_wh = leistung * dauer
                    solaranteil = solar_wh / gesamt_wh if gesamt_wh > 0 else 0.0

                    # Auch die konkrete halbstündige Auswahl muss die
                    # Solar-Schwelle erfüllen.
                    if solaranteil + 1e-9 < schwelle:
                        continue

                    kandidaten_fenster.append({
                        "von": von,
                        "bis": von + dauer,
                        "dauer": dauer,
                        "solar_wh": solar_wh,
                        "gesamt_wh": gesamt_wh,
                        "solaranteil": solaranteil,
                    })

            st.write(
                f"**{f['geraet']}** – {f['programm']} "
                f"({leistung:.0f} W, Prio {f.get('prioritaet', 'normal')})"
            )

            if not kandidaten_fenster:
                st.warning("Kein konfliktfreies passendes Zeitfenster mehr frei.")
                continue

            # Solarreichste und früheste Möglichkeit zuerst:
            # Sie ist die vorausgewählte Empfehlung.
            kandidaten_fenster.sort(
                key=lambda k: (
                    -k["solaranteil"],
                    -k["solar_wh"],
                    k["von"],
                )
            )

            # Ein neuer Widget-Schlüssel wird erzeugt, wenn sich die gültigen
            # Möglichkeiten geändert haben. So bleibt keine veraltete Auswahl hängen.
            signatur = hash(
                tuple(
                    (round(k["von"] * 2), round(k["bis"] * 2))
                    for k in kandidaten_fenster
                )
            )


            wahl_index = st.selectbox(
                "Zeitfenster wählen – Empfehlung ist vorausgewählt",
                options=list(range(len(kandidaten_fenster))),
                index=0,
                format_func=lambda i: (
                    f"{'Empfehlung: ' if i == 0 else ''}"
                    f"{zeit_im_horizont(kandidaten_fenster[i]['von'])} bis "
                    f"{zeit_im_horizont(kandidaten_fenster[i]['bis'])} "
                    f"({dauer_text(kandidaten_fenster[i]['dauer'])}, "
                    f"{kandidaten_fenster[i]['solaranteil'] * 100:.0f} % Solar)"
                ),
                key=f"fensterwahl_{f['id']}_{signatur}",
            )

            beste_wahl = kandidaten_fenster[wahl_index]

            von = beste_wahl["von"]
            bis = beste_wahl["bis"]
            solar_wh = beste_wahl["solar_wh"]
            gesamt_wh = beste_wahl["gesamt_wh"]

            st.success(
                f"Automatisch zugeteilt: "
                f"{zeit_im_horizont(von)} bis {zeit_im_horizont(bis)} "
                f"({dauer_text(bis - von)}, "
                f"{beste_wahl['solaranteil'] * 100:.0f} % Solar)"
            )

            # Die Zuteilung für weitere Geräte blockieren und Solar abziehen.
            abziehen(rest, von, leistung, bis - von)

            gewaehlt.append(
                (
                    f["geraet"],
                    f["programm"],
                    von,
                    bis,
                    solar_wh,
                    gesamt_wh - solar_wh,
                )
            )

            start_at = prognose_start + timedelta(hours=float(von))
            end_at = prognose_start + timedelta(hours=float(bis))

            gewaehlt_persistiert.append({
                "id": f["id"],
                "geraet": f["geraet"],
                "programm": f["programm"],
                "start_at": start_at.isoformat(),
                "end_at": end_at.isoformat(),
            })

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
                       "Start": zeit_im_horizont(e["start_h"]),
                       "Ende": zeit_im_horizont(e["ende_h"]),
                       "Dauer": dauer_text(e["ende_h"] - e["start_h"]),
                       "Solar (Wh, skaliert)": e["solar_wh"],
                       "Netz (Wh)": e["netz_wh"],
                       "Solar %": e["solaranteil"] * 100,
                       "_start": e["start_h"]})
    for g, p, von, bis, solar_wh, netz_wh in gewaehlt:
        gesamt = solar_wh + netz_wh
        zeilen.append({"Gerät": g, "Programm": p,
                       "Start": zeit_im_horizont(von),
                       "Ende": zeit_im_horizont(bis),
                       "Dauer": dauer_text(bis - von),
                       "Solar (Wh, skaliert)": solar_wh,
                       "Netz (Wh)": netz_wh, 
                       "Solar %": solar_wh / gesamt * 100 if gesamt > 0 else 0,
                       "_start": von})

    # Fix geplante Geräte mit absoluten Zeitpunkten speichern.
    neuer_gespeicherter_plan = []

    for aid, eintrag in planer.items():
        if eintrag["start_h"] is None:
            continue

        start_at = prognose_start + timedelta(hours=float(eintrag["start_h"]))
        end_at = prognose_start + timedelta(hours=float(eintrag["ende_h"]))

        neuer_gespeicherter_plan.append({
            "id": aid,
            "geraet": eintrag["geraet"],
            "programm": eintrag["programm"],
            "start_at": start_at.isoformat(),
            "end_at": end_at.isoformat(),
        })

    # Auch automatisch gewählte Fenster übernehmen.
    neuer_gespeicherter_plan.extend(gewaehlt_persistiert)

    st.session_state.geplanter_plan = neuer_gespeicherter_plan
    speichere_app_zustand()
        
    zeilen.sort(key=lambda z: z["_start"])

    st.subheader("Ergebnis")
    if zeilen:
        df = pd.DataFrame(zeilen).drop(columns=["_start"])
        st.dataframe(df.style.format({"Solar (Wh, skaliert)": "{:,.0f}", "Netz (Wh)": "{:,.0f}", "Solar %": "{:.0f}%"}))
        st.metric("Solar gesamt (Wh, skaliert)", int(round(df["Solar (Wh, skaliert)"].sum())))
        st.metric("Netz gesamt (Wh)", int(round(df["Netz (Wh)"].sum())))

    if ohne:
        st.warning("Kein Platz im Plan: " + ", ".join(f"{aid.rsplit('_', 1)[0]} ({g})" for aid, g in ohne))

    st.subheader("Prognose, Verbrauch und verbleibende Solarleistung")


    verbrauch_pro_stunde = [0.0] * len(prognose)


    def add_verbrauch(start_h, ende_h, leistung_w):
        for stunde in range(len(verbrauch_pro_stunde)):
            ueberlappung_h = max(
                0.0,
                min(ende_h, stunde + 1) - max(start_h, stunde),
            )
            verbrauch_pro_stunde[stunde] += leistung_w * ueberlappung_h


    for eintrag in planer.values():
        if eintrag["start_h"] is None:
            continue

        dauer_h = eintrag["ende_h"] - eintrag["start_h"]
        if dauer_h > 0:
            leistung_w = eintrag["gesamt_wh"] / dauer_h
            add_verbrauch(
                eintrag["start_h"],
                eintrag["ende_h"],
                leistung_w,
            )

    for geraet, programm, von, bis, _solar_wh, _netz_wh in gewaehlt:
        add_verbrauch(von, bis, leistung_von(geraet, programm))


    prognose_werte = (
        pd.to_numeric(pd.Series(prognose), errors="coerce")
        .replace([float("inf"), float("-inf")], 0)
        .fillna(0)
        .clip(lower=0)
        .tolist()
    )


    rest_werte = [
        max(0.0, pv - verbrauch)
        for pv, verbrauch in zip(prognose_werte, verbrauch_pro_stunde)
    ]

    # Zeitpunkte der Prognose bleiben auf vollen Stunden.
    diagramm_start = pd.Timestamp(prognose_start).tz_localize(None)
    zeiten = pd.date_range(
        start=diagramm_start,
        periods=len(prognose),
        freq="h",
    )

    tabelle = pd.DataFrame(
        {
            "Prognose (W, skaliert)": prognose_werte,
            "Rest (W, skaliert)": rest_werte,
            "Verbrauch (W, Geräte)": verbrauch_pro_stunde,
        },
        index=zeiten,
    )

    # Vergangene Stunden aus der Anzeige entfernen.
    diagramm_von = pd.Timestamp(horizont_start).tz_localize(None)
    diagramm_bis = diagramm_von + pd.Timedelta(hours=48)

    tabelle = tabelle.loc[
        (tabelle.index >= diagramm_von)
        & (tabelle.index < diagramm_bis)
    ]

    plot_df = (
        tabelle.rename_axis("Zeit")
        .reset_index()
        .melt(
            id_vars="Zeit",
            var_name="Reihe",
            value_name="Leistung",
        )
    )

    plot_df["Reihe"] = plot_df["Reihe"].map({
        "Prognose (W, skaliert)": "Prognose",
        "Rest (W, skaliert)": "Rest",
        "Verbrauch (W, Geräte)": "Verbrauch",
    })


    plot_df["Energie_Wh"] = plot_df["Leistung"]

    reihenfolge = ["Prognose", "Rest", "Verbrauch"]


    tooltip_df = (
        plot_df.pivot(
            index="Zeit",
            columns="Reihe",
            values="Energie_Wh",
        )
        .reset_index()
    )
    tooltip_df.columns.name = None

    nearest = alt.selection_point(
        fields=["Zeit"],
        nearest=True,
        on="pointerover",
        clear="view:pointerleave",
        empty=False,
    )

    line = alt.Chart(plot_df).mark_line().encode(
        x=alt.X("Zeit:T", title="Zeit"),
        y=alt.Y("Leistung:Q", title="Leistung (W)"),
        color=alt.Color(
            "Reihe:N",
            sort=reihenfolge,
            scale=alt.Scale(
                domain=reihenfolge,
                range=["#1f77b4", "#9edae5", "#ff7f0e"],
            ),
            title=None,
        ),
    )

    hervorgehobene_punkte = line.mark_point(size=55).encode(
        opacity=alt.condition(nearest, alt.value(1), alt.value(0)),
    )

    tooltip_felder = [
        alt.Tooltip(
            "Zeit:T",
            title="Tag und Uhrzeit",
            format="%d.%m.%Y %H:%M",
        ),
        alt.Tooltip("Verbrauch:Q", title="Verbrauch (Wh)", format=",.0f"),
        alt.Tooltip("Rest:Q", title="Rest (Wh)", format=",.0f"),
        alt.Tooltip("Prognose:Q", title="Prognose (Wh)", format=",.0f"),
    ]

    selectors = (
        alt.Chart(tooltip_df)
        .mark_point(opacity=0)
        .encode(
            x=alt.X("Zeit:T"),
            tooltip=tooltip_felder,
        )
        .add_params(nearest)
    )

    tooltip_linie = (
        alt.Chart(tooltip_df)
        .mark_rule(color="gray")
        .encode(
            x="Zeit:T",
            opacity=alt.condition(nearest, alt.value(0.35), alt.value(0)),
        )
    )

    chart = alt.layer(
        line,
        hervorgehobene_punkte,
        tooltip_linie,
        selectors,
    ).properties(height=300)

    st.altair_chart(chart, width="stretch")

speichere_app_zustand()

    #    python -m streamlit run src/app.py
    #    taskkill /F /IM python.exe