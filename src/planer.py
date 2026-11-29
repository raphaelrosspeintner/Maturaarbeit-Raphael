from geraete import (GERAETE, STANDARD_KAPAZITAET, KONFLIKT_GRUPPEN, IGNORIERE_UEBERLAPPUNG, PARALELE_PROGRAMME)

PROZENTANTEIL_BESSER = 0.20
SCHRITTWEITE_H = 0.16666666
MIN_SOLARANTEIL = 0.8
TOLERANZ_WUNSCH_H = 0.5

def zeit_text(stunde_float):
    
    tag = "heute" if stunde_float < 24 else "morgen"
    s = stunde_float % 24
    hh = int(s)
    mm = int(round((s - hh) * 60))
    if mm == 60:
        hh += 1
        mm = 0
    return f"{tag} {hh:02d}:{mm:02d}"




def verbrauch_pro_stunde(start_h, leistung_w, dauer_h):
   
    ergebnis = []
    t = start_h
    ende = start_h + dauer_h
    while t < ende - 1e-6:
        stunde = int(t)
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
    gleichzeitig_gleich = 0

    for e in plan.values():
        if e["start_h"] is None:
            continue
        if e["geraet"] in IGNORIERE_UEBERLAPPUNG:
            continue

        ueberlappt = start < e["ende_h"] - 1e-6 and a_ende > e["start_h"] + 1e-6
        if not ueberlappt:
            continue

        if e["geraet"] == a["geraet"]:
            if a["programm"] == e["programm"]:
                gleichzeitig_gleich += 1
            elif a["geraet"] not in PARALELE_PROGRAMME:
                return True

        for gruppe in KONFLIKT_GRUPPEN:
            if a["geraet"] in gruppe and e["geraet"] in gruppe and a["geraet"] != e["geraet"]:
                return True 

    return gleichzeitig_gleich >= kapazitaet(a["geraet"], a["programm"])
                



def kandidaten(a, laenge, fruehste, spaetester):
  
    letzer = laenge - a["dauer_h"]
    if spaetester is not None:
        letzer = min(letzer, spaetester)

    liste = []
    t = fruehste
    while t <= letzer + 1e-6:
        liste.append(t)
        t += SCHRITTWEITE_H
    return liste




def finde_besten_start(a, verfuegbar_w, fruehste, spaetester, modus, plan, modus_netz):
    """
    modus: "frueh"(so früh wie möglich), "solar" (möglichst viel Solarenergie)
    modus_netz: "alle_platz", "wenig_netz"
    Rückgabe: (start_h, solar_wh) oder (None, 0.0) wenn kein Start möglich
    """
    leistung, dauer = a["leistung_w"], a["dauer_h"]
    gesamt_wh = leistung * dauer

    if a.get("wunschzeit_h") is not None:
        w = a["wunschzeit_h"]
        t = max(fruehste, w - TOLERANZ_WUNSCH_H)
        cands = []
        while t <= w + TOLERANZ_WUNSCH_H + 1e-6:
            cands.append(t)
            t += SCHRITTWEITE_H / 2
        cands.sort(key=lambda t: abs(t - w))
        cands = [t for t in cands if t + dauer <= len(verfuegbar_w) + 1e-6]
        if spaetester is not None:
            cands = [t for t in cands if t <= spaetester + 1e-6]
    else:
        cands = kandidaten(a, len(verfuegbar_w), fruehste, spaetester)


    cands = [t for t in cands if not konflikte(a, t, plan)]
    if not cands:
        return None, 0.0

    bewertet = [(t, solar_energie(t, leistung, dauer, verfuegbar_w)) for t in cands]

    if modus_netz == "wenig_netz":
        bewertet = [(t, s) for t, s in bewertet if gesamt_wh <= 0 or s / gesamt_wh >= MIN_SOLARANTEIL]
        if not bewertet:
            return None, 0.0

    if modus == "frueh":
        bewertet.sort(key=lambda x: x[0])
        return bewertet[0]

    heute = [(t, s) for t, s in bewertet if t < 24]
    morgen = [(t, s) for t, s in bewertet if t >= 24]

    for t, s in heute:
        if gesamt_wh > 0 and s >= gesamt_wh - 1e-6:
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




def _plane_paar(erster, zweiter, verfuegbar, fruehste, modus, plan, modus_netz):
   
    gesamtdauer = erster["dauer_h"] + zweiter["dauer_h"]
    gesamt_wh = (erster["leistung_w"] * erster["dauer_h"] + zweiter["leistung_w"] * zweiter["dauer_h"])

    cands = []
    t = fruehste
    while t + gesamtdauer <= len(verfuegbar) + 1e-6:
        cands.append(t)
        t += SCHRITTWEITE_H

    bewertet = []
    for t in cands:
        t2 = t + erster["dauer_h"]
        if konflikte(erster, t, plan) or konflikte(zweiter, t2, plan):
            continue
        s = solar_energie(t, erster["leistung_w"], erster["dauer_h"], verfuegbar) + solar_energie(t2, zweiter["leistung_w"], zweiter["dauer_h"], verfuegbar)
        bewertet.append((t, s))

    if modus_netz == "wenig_netz":
        bewertet = [(t, s) for t, s in bewertet if gesamt_wh <= 0 or s / gesamt_wh >= MIN_SOLARANTEIL]
        
    if not bewertet:
        return None, 0.0

    if modus == "frueh":
        bewertet.sort(key=lambda x: x[0])
        return bewertet[0]

    for t, s in bewertet:
        if t < 24 and s >= gesamt_wh - 1e-6:
            return t, s

    heute = [(t, s) for t, s in bewertet if t < 24]
    morgen = [(t, s) for t, s in bewertet if t >= 24]
    bh = max(heute, key=lambda x: x[1]) if heute else None
    bm = max(morgen, key=lambda x: x[1]) if morgen else None
    if bh is None:
        return bm if bm else (None, 0.0)
    if bm is None:
        return bh
    if bm[1] > bh[1] * (1 + PROZENTANTEIL_BESSER):
        return bm
    return bh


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
    auftrag_by_id = {a["id"]: a for a in auftraege}
    nach = {}
    direkt_nach = {}

    for a in auftraege:
        b = a.get("beziehung")
        if not b:
            continue
        art, andere = b
        if art == "nach":
            nach[a["id"]] = andere
        elif art == "direkt_nach":
            direkt_nach[a["id"]] = andere
        elif art == "vor":
            nach[andere] = a["id"]

    offen = sorted(
        auftraege, key=lambda a: (
            0 if a.get("wunschzeit_h") is not None else 1,
            PRIO_WERT[a.get("prioritaet", "normal")],
            -(a["leistung_w"] * a["dauer_h"]),
        ), 
    )

    erledigt_als_paar = set()
    while offen:
        fortschritt = False

        for a in list(offen):
            if a not in offen:
                continue
            aid = a["id"]
            if aid in erledigt_als_paar:
                offen.remove(a)
                fortschritt = True
                continue

            if aid in direkt_nach:
                vorg_id = direkt_nach[aid]
                if vorg_id in ids and vorg_id not in plan:
                    erster = auftrag_by_id[vorg_id]
                    start, solar = _plane_paar(erster, a, verfuegbar,
                                               aktuelle_stunde, modus, plan, modus_netz)
                    if start is None:
                        grund = ("zu wenig Solar" if modus_netz == "wenig_netz"
                                 else "kein Zeitfenster/Konflikt")
                        plan[vorg_id] = _leer(erster, grund)
                        plan[aid] = _leer(a, grund)
                        ohne_platz += [(vorg_id, grund), (aid, grund)]
                    else:
                        t2 = start + erster["dauer_h"]
                        s1 = solar_energie(start, erster["leistung_w"], erster["dauer_h"], verfuegbar)
                        s2 = solar_energie(t2, a["leistung_w"], a["dauer_h"], verfuegbar)
                        abziehen(verfuegbar, start, erster["leistung_w"], erster["dauer_h"])
                        abziehen(verfuegbar, t2, a["leistung_w"], a["dauer_h"])
                        plan[vorg_id] = _eintrag(erster, start, s1)
                        plan[aid] = _eintrag(a, t2, s2)

                    erledigt_als_paar.update({vorg_id, aid})
                    for x in (erster, a):
                        if x in offen:
                            offen.remove(x)
                    fortschritt = True
                    continue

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
            
            start, solar = finde_besten_start(a, verfuegbar, frueheste, spaetester, modus, plan, modus_netz)
           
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
    for h_ in range(int(ab_stunde), len(prognose_wh)):
        ok = prognose_wh[h_] >= leistung_w * min_solaranteil
        if ok and start is None:
            start = h_
        elif not ok and start is not None:
            fenster.append((start, h_, h_ - start))
            start = None
    if start is not None:
        fenster.append((start, len(prognose_wh), len(prognose_wh) - start))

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

    #prognose = [w / 4 for w in prognose]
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