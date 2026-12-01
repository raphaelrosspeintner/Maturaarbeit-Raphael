from geraete import (GERAETE, STANDARD_KAPAZITAET, KONFLIKT_GRUPPEN, IGNORIERE_UEBERLAPPUNG, PARALELE_PROGRAMME)

PROZENTANTEIL_BESSER = 0.20
SCHRITTWEITE_H = 1/6
MIN_SOLARANTEIL = 0.8
TOLERANZ_WUNSCH_H = 0.5

def zeit_text(stunde_float):
    gesamt_min = int(round(stunde_float * 60))
    tag = "heute" if gesamt_min < 24 * 60 else "morgen"
    minuten_im_tag = gesamt_min % (24 * 60)
    hh, mm = divmod(minuten_im_tag, 60)
    return f"{tag} {hh:02d}:{mm:02d}"



def verbrauch_pro_stunde(start_h, leistung_w, dauer_h):
   
    ergebnis = []
    t = start_h
    ende = start_h + dauer_h
    while t < ende - 1e-9:
        stunde = int(t + 1e-9)
        bis = min(stunde + 1, ende)
        anteil = bis - t
        ergebnis.append((stunde, leistung_w * anteil))
        t = bis
    return ergebnis




def solar_energie(start_h, leistung_w, dauer_h, verfuegbar_w):
   
    gedeckt = 0.0
    for stunde, wh in verbrauch_pro_stunde(start_h, leistung_w, dauer_h):
        if stunde >= len(verfuegbar_w):
            break
        gedeckt += min(wh, verfuegbar_w[stunde])
    return gedeckt




def abziehen(verfuegbar_w, start_h, leistung_w, dauer_h):
   
    for stunde, wh in verbrauch_pro_stunde(start_h, leistung_w, dauer_h):
        if stunde < len(verfuegbar_w):
            verfuegbar_w[stunde] = max(0.0, verfuegbar_w[stunde] - wh)




def erstelle_auftrag(geraet, programm, nummer, dauer_h=None, beziehung=None, prioritaet="normal", wunschzeit_h=None):
   
    info = GERAETE[geraet]
    p = info["programme"][programm]

    if info["typ"] == "fix":
        dauer = p["dauer_h"]
        leistung = p["kwh"] * 1000 / dauer
    elif info["typ"] == "kurz":
        dauer = p["dauer_h"]
        leistung = p["leistung_w"]
    else:
        if dauer_h is None:
            raise ValueError(f"{geraet}:Dauer muss angegeben werden.")
        dauer = dauer_h
        leistung = p["leistung_w"]

    return {
        "id": f"{geraet}_{nummer}",
        "geraet": geraet,
        "programm": programm,
        "leistung_w": leistung,
        "dauer_h": dauer,
        "beziehung": beziehung,
        "prioritaet": prioritaet,
        "wunschzeit_h": wunschzeit_h,
    }
    



def kapazitaet(geraet, programm):
   
    prog = GERAETE[geraet]["programme"].get(programm, {})
    return prog.get("kapazitaet", STANDARD_KAPAZITAET)




def konflikte(a, start, plan):
 
    if a["geraet"] in IGNORIERE_UEBERLAPPUNG:
        return False

    a_ende = start + a["dauer_h"]
    gleiche_intervalle = [(start, a_ende)]

    for e in plan.values():
        if e["start_h"] is None:
            continue
        if e["geraet"] in IGNORIERE_UEBERLAPPUNG:
            continue

        ueberlappt = start < e["ende_h"] - 1e-9 and a_ende > e["start_h"] + 1e-9
        if not ueberlappt:
            continue

        if e["geraet"] == a["geraet"]:
            if a["programm"] == e["programm"]:
                gleiche_intervalle.append((e["start_h"], e["ende_h"]))
            elif a["geraet"] not in PARALELE_PROGRAMME:
                return True

        for gruppe in KONFLIKT_GRUPPEN:
            if a["geraet"] in gruppe and e["geraet"] in gruppe and a["geraet"] != e["geraet"]:
                return True 

    ereignisse = []
    for start_i, ende_i in gleiche_intervalle:
        ereignisse.append((start_i, 1))
        ereignisse.append((ende_i, -1))

    ereignisse.sort(key=lambda x: (x[0], x[1]))

    aktiv = 0
    maximum = 0
    for _, aenderung in ereignisse:
        aktiv += aenderung
        maximum = max(maximum, aktiv)

    return maximum > kapazitaet(a["geraet"], a["programm"])
                



def kandidaten(a, laenge, fruehste):
  
    letzer = laenge - a["dauer_h"]

    liste = []
    t = fruehste
    while t <= letzer + 1e-9:
        liste.append(round(t * 60) / 60)
        t += SCHRITTWEITE_H
    return liste




def finde_besten_start(a, verfuegbar_w, fruehste, modus, plan, modus_netz):
    """
    modus: "frueh"(so früh wie möglich), "solar" (möglichst viel Solarenergie)
    modus_netz: "alle_platz", "wenig_netz"
    Rückgabe: (start_h, solar_wh) oder (None, 0.0) wenn kein Start möglich
    """
    leistung, dauer = a["leistung_w"], a["dauer_h"]
    gesamt_wh = leistung * dauer

    w = a.get("wunschzeit_h")
    if w is not None:
        t = max(fruehste, w - TOLERANZ_WUNSCH_H)
        cands = []
        while t <= w + TOLERANZ_WUNSCH_H + 1e-9:
            cands.append(round(t * 60) / 60)
            t += SCHRITTWEITE_H / 2
        cands = [t for t in cands if t + dauer <= len(verfuegbar_w) + 1e-9]
    else:
        cands = kandidaten(a, len(verfuegbar_w), fruehste)

    cands = [t for t in cands if not konflikte(a, t, plan)]
    if not cands:
        return None, 0.0

    bewertet = [(t, solar_energie(t, leistung, dauer, verfuegbar_w)) for t in cands]

    if modus_netz == "wenig_netz":
        gefiltert = [(t, s) for t, s in bewertet if gesamt_wh <= 0 or s / gesamt_wh >= MIN_SOLARANTEIL]

        if gefiltert:
            bewertet = gefiltert
        elif a.get("prioritaet") != "hoch":
            return None, 0.0

    if modus == "frueh":
        w = a.get("wunschzeit_h")
        if w is not None:
            bewertet.sort(key=lambda x: (abs(x[0] - w), x[0]))
        else:
            bewertet.sort(key=lambda x: x[0])
        return bewertet[0]

    heute = [(t, s) for t, s in bewertet if t < 24]
    morgen = [(t, s) for t, s in bewertet if t >= 24]

    for t, s in heute:
        if gesamt_wh > 0 and s >= gesamt_wh - 1e-9:
            return t, s

    bester_heute = max(heute, key=lambda x: x[1]) if heute else None
    bester_morgen = max(morgen, key=lambda x: x[1]) if morgen else None

    if bester_heute is None:
        return bester_morgen if bester_morgen else (None, 0.0)
    if bester_morgen is None:
        return bester_heute
    if bester_morgen[1] > bester_heute[1] * (1 + PROZENTANTEIL_BESSER):
        return bester_morgen
    return bester_heute




PRIO_WERT = {"hoch": 0, "normal": 1, "niedrig": 2}




def _eintrag(a, start, solar_wh):
 
    gesamt_wh = a["leistung_w"] * a["dauer_h"]
    solar_wh = min(solar_wh, gesamt_wh)
    return {
        "geraet": a["geraet"],
        "programm": a["programm"],
        "start_h": start,
        "ende_h": start + a["dauer_h"],
        "gesamt_wh": gesamt_wh,
        "solar_wh": solar_wh,
        "netz_wh": gesamt_wh - solar_wh,
        "solaranteil": solar_wh / gesamt_wh if gesamt_wh > 0 else 0.0,
    }




def _leer(a, grund):
  
    return {
        "geraet": a["geraet"],
        "programm": a["programm"],
        "start_h": None,
        "ende_h": None,
        "gesamt_wh": a["leistung_w"] * a["dauer_h"],
        "solar_wh": 0.0,
        "netz_wh": 0.0,
        "solaranteil": 0.0,
        "grund": grund,
    }




def plane(auftraege, prognose_wh, aktuelle_stunde=0, modus="solar", modus_netz="alle_platz"):

    verfuegbar = list(prognose_wh)
    plan = {}
    ohne_platz = []
    ids = [a["id"] for a in auftraege]
    nach = {}

    for a in auftraege:
        b = a.get("beziehung")
        if not b:
            continue
        art, andere = b
        if art == "nach":
            nach[a["id"]] = andere
        elif art == "vor":
            nach[andere] = a["id"]

    offen = sorted(
        auftraege, key=lambda a: (
            PRIO_WERT[a.get("prioritaet", "normal")],
            a.get("wunschzeit_h") is None,
            -(a["leistung_w"] * a["dauer_h"]),
        ), 
    )

    while offen:
        fortschritt = False

        for a in list(offen):
            if a not in offen:
                continue
            aid = a["id"]


            vorgaenger = nach.get(aid)
            if vorgaenger and vorgaenger in ids and vorgaenger not in plan:
                continue

            frueheste = aktuelle_stunde
            if vorgaenger and vorgaenger in plan:
                if plan[vorgaenger]["start_h"] is None:
                    plan[aid] = _leer(a, "Vorgänger ohne Platz")
                    ohne_platz.append((aid, "Vorgänger ohne Platz"))
                    offen.remove(a)
                    fortschritt = True
                    continue
                frueheste = plan[vorgaenger]["ende_h"]

            spaetester = None
            
            start, solar = finde_besten_start(a, verfuegbar, frueheste, modus, plan, modus_netz)
           
            if start is None:
                if a.get("wunschzeit_h") is not None:
                    grund = "Wunschzeit nicht möglich (Konflikt)"
                elif modus_netz == "wenig_netz":
                    grund = "zu wenig Solar"
                else:
                    grund = "kein Zeitfenster/Konflikt"
                plan[aid] = _leer(a, grund)
                ohne_platz.append((aid, grund))
            else:
                abziehen(verfuegbar, start, a["leistung_w"], a["dauer_h"])
                plan[aid] = _eintrag(a, start, solar)

            offen.remove(a)
            fortschritt = True


        if not fortschritt:
            for a in offen:
                plan[a["id"]] = _leer(a, "Abhängigkeit nicht auflösbar")
                ohne_platz.append((a["id"], "Abhängigkeit nicht auflösbar"))
            break

    return plan, ohne_platz, verfuegbar




def finde_fenster(leistung_w, prognose_wh, ab_stunde=0, min_solaranteil=0.8):
    fenster = []
    start = None
    ab_stunde = max(float(ab_stunde), 0.0)

    erste_stunde = int(ab_stunde)

    for h_ in range(erste_stunde, len(prognose_wh)):
        ok = prognose_wh[h_] >= leistung_w * min_solaranteil

        if ok and start is None:
            start = max(float(h_), ab_stunde)

        elif not ok and start is not None:
            if h_ > start:
                fenster.append((start, float(h_), h_ - start))
            start = None

    if start is not None and len(prognose_wh) > start:
        ende = float(len(prognose_wh))
        fenster.append((start, ende, ende - start))

    fenster.sort(key=lambda f: f[2], reverse=True)
    return fenster




def drucke_plan(plan, ohne_platz):
   
    gesamt_solar = gesamt_netz = 0.0
    for aid, e in sorted(plan.items(),
                         key=lambda x: (x[1]["start_h"] is None, x[1]["start_h"] or 0)):
        if e["start_h"] is None:
            continue
        print(f"{aid} ({e['programm']}): {zeit_text(e['start_h'])} bis "
              f"{zeit_text(e['ende_h'])} | Solar {e['solar_wh']:.0f} Wh, "
              f"Netz {e['netz_wh']:.0f} Wh ({e['solaranteil']*100:.0f} % Solar)")
        gesamt_solar += e["solar_wh"]
        gesamt_netz += e["netz_wh"]

    if ohne_platz:
        print("\nKein Platz im Plan:")
        for aid, grund in ohne_platz:
            print(f"  - {aid}: {grund}")

    print(f"\nGesamt: Solar {gesamt_solar:.0f} Wh, Netz {gesamt_netz:.0f} Wh")




if __name__ == "__main__":
    prognose = [0]*6 + [200, 600, 1200, 2000, 2800, 3200, 3400, 3200, 2800, 2000,
                        1200, 600, 200] + [0]*5 \
             + [0]*6 + [300, 900, 1800, 2800, 3600, 4000, 4200, 4000, 3600, 2800,
                        1800, 900, 300] + [0]*5

    auftraege = [
        erstelle_auftrag("Waschmaschine", "Baumwolle Eco 60 °C (8 kg)", 1),
        erstelle_auftrag("Geschirrspüler", "Normal 50 °C", 1),
        erstelle_auftrag("Kochherd", "Kleines Feld (14,5 cm)", 1, dauer_h=1.0,
                         prioritaet="hoch", wunschzeit_h=12),
        erstelle_auftrag("Kochherd", "Kleines Feld (14,5 cm)", 2, dauer_h=1.0,
                         prioritaet="hoch", wunschzeit_h=12),
        erstelle_auftrag("Kochherd", "Kleines Feld (14,5 cm)", 3, dauer_h=1.0,
                         prioritaet="hoch", wunschzeit_h=12),
        erstelle_auftrag("Staubsauger", "Med", 1, dauer_h=0.5),
        erstelle_auftrag("PC", "Gaming", 1, dauer_h=2.0),
        erstelle_auftrag("Kaffeemaschine", "Espresso", 1),
    ]

    for modus_netz in ("alle_platz", "wenig_netz"):
        print(f"\n===== Netz-Modus: {modus_netz} =====")
        plan, ohne, rest = plane(auftraege, prognose, aktuelle_stunde=8,
                           modus="solar", modus_netz=modus_netz)
        drucke_plan(plan, ohne)

        print("\nKochfenster Grosses Feld (2200 W):")
        schwelle = MIN_SOLARANTEIL if modus_netz =="wenig_netz" else 0.3
        fenster = finde_fenster(2200, rest, ab_stunde=8, min_solaranteil=schwelle)
        if not fenster:
            print(" Kein Passendes Fenster gefunden.")
        for s, e,d in fenster[:3]:
            print(f"  {zeit_text(s)} bis {zeit_text(e)} ({d} h)")