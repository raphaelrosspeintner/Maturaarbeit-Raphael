from geraete import (GERAETE, STANDARD_KAPAZITAET, KONFLIKT_GRUPPEN, IGNORIERE_UEBERLAPPUNG, PARALELE_PROGRAMME)
from math import ceil, isfinite, ceil

PROZENTANTEIL_BESSER = 0.20
SCHRITTWEITE_H = 1/6
MIN_SOLARANTEIL = 0.8
TOLERANZ_WUNSCH_H = 0.5
SEKUNDEN_PRO_STUNDE = 3600

class SolarRest(list):
    """Verbleibende Solarenergie pro Sekunde, in Wh je Sekundenschritt."""

    @classmethod
    def aus_stunden(cls, prognose_w):
        rest = cls()

        for wert in prognose_w:
            watt = float(wert)
            if not isfinite(watt) or watt < 0:
                watt = 0.0

            # Eine Stundenleistung von z. B. 3600 W entspricht
            # 1 Wh je Sekunde über diese Stunde.
            rest.extend([watt / SEKUNDEN_PRO_STUNDE] * SEKUNDEN_PRO_STUNDE)

        return rest

    def copy(self):
        return SolarRest(self)

    def stundenwerte(self):
        """Solar-Rest je Stunde; für Anzeige und Fenstersuche."""
        return [
            sum(self[i:i + SEKUNDEN_PRO_STUNDE])
            for i in range(0, len(self), SEKUNDEN_PRO_STUNDE)
        ]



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




def _sekunden_bereich(start_h, dauer_h, anzahl_sekunden):
    start_s = max(0, int(round(start_h * SEKUNDEN_PRO_STUNDE)))
    ende_s = int(round((start_h + dauer_h) * SEKUNDEN_PRO_STUNDE))
    return range(start_s, min(ende_s, anzahl_sekunden))


def solar_energie(start_h, leistung_w, dauer_h, verfuegbar):
    if not isinstance(verfuegbar, SolarRest):
        raise TypeError(
            "verfuegbar muss ein SolarRest sein. "
            "In plane() wird er automatisch erstellt."
        )

    if leistung_w <= 0 or dauer_h <= 0:
        return 0.0

    verbrauch_wh_pro_sekunde = leistung_w / SEKUNDEN_PRO_STUNDE

    return sum(
        min(verbrauch_wh_pro_sekunde, max(0.0, verfuegbar[s]))
        for s in _sekunden_bereich(
            start_h, dauer_h, len(verfuegbar)
        )
    )

def abziehen(verfuegbar, start_h, leistung_w, dauer_h):
    if not isinstance(verfuegbar, SolarRest):
        raise TypeError(
            "verfuegbar muss ein SolarRest sein. "
            "In plane() wird er automatisch erstellt."
        )

    if leistung_w <= 0 or dauer_h <= 0:
        return

    verbrauch_wh_pro_sekunde = leistung_w / SEKUNDEN_PRO_STUNDE

    for s in _sekunden_bereich(start_h, dauer_h, len(verfuegbar)):
        solar_verbraucht = min(
            verbrauch_wh_pro_sekunde,
            max(0.0, verfuegbar[s]),
        )
        verfuegbar[s] -= solar_verbraucht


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
        liste.append(ceil(t * 60 - 1e-9) / 60)
        t += SCHRITTWEITE_H
    return liste




def finde_besten_start(a, verfuegbar_w, fruehste, modus, plan, modus_netz, horizont_ende=None):
    """
    modus: "frueh"(so früh wie möglich), "solar" (möglichst viel Solarenergie)
    modus_netz: "alle_platz", "wenig_netz"
    Rückgabe: (start_h, solar_wh) oder (None, 0.0) wenn kein Start möglich
    """
    leistung, dauer = a["leistung_w"], a["dauer_h"]
    horizont_h = len(verfuegbar_w) / SEKUNDEN_PRO_STUNDE
    if horizont_ende is not None:
        horizont_h = min(horizont_h, float(horizont_ende))
    gesamt_wh = leistung * dauer

    w = a.get("wunschzeit_h")
    if a.get("_direkt_nach_vorgaenger"):
        # Bei einer "nach"-Beziehung ist kein Wunschzeit-/Solar-Optimieren
        # erlaubt: der Start ist exakt das Ende des Vorgängers.
        cands = [fruehste] if fruehste + dauer <= horizont_h + 1e-9 else []
    elif w is not None:
        t = max(fruehste, w - TOLERANZ_WUNSCH_H)
        cands = []
        while t <= w + TOLERANZ_WUNSCH_H + 1e-9:
            cands.append(round(t * 60) / 60)
            t += SCHRITTWEITE_H / 2
        cands = [t for t in cands if t + dauer <= horizont_h + 1e-9]
    else:
        cands = kandidaten(a, horizont_h, fruehste)

    cands = [t for t in cands if not konflikte(a, t, plan)]
    if not cands:
        return None, 0.0

    bewertet = [(t, solar_energie(t, leistung, dauer, verfuegbar_w)) for t in cands]

    if modus_netz == "wenig_netz" and not a.get("_direkt_nach_vorgaenger"):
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

def validiere_eingaben(auftraege, modus, modus_netz):
    if modus not in {"frueh", "solar"}:
        raise ValueError(f"Ungültiger Planungsmodus: {modus!r}")

    if modus_netz not in {"alle_platz", "wenig_netz"}:
        raise ValueError(f"Ungültiger Netz-Modus: {modus_netz!r}")

    ids = [a["id"] for a in auftraege]
    if len(ids) != len(set(ids)):
        raise ValueError("Auftrags-IDs müssen eindeutig sein.")

    bekannte_ids = set(ids)

    for a in auftraege:
        try:
            dauer = float(a["dauer_h"])
            leistung = float(a["leistung_w"])
        except (KeyError, TypeError, ValueError) as fehler:
            raise ValueError(
                f"Ungültige Dauer oder Leistung für Auftrag {a.get('id')!r}."
            ) from fehler

        if not isfinite(dauer) or dauer <= 0:
            raise ValueError(f"Ungültige Dauer für {a['id']}: {dauer!r}")

        if not isfinite(leistung) or leistung <= 0:
            raise ValueError(f"Ungültige Leistung für {a['id']}: {leistung!r}")

        if a.get("prioritaet", "normal") not in PRIO_WERT:
            raise ValueError(
                f"Ungültige Priorität für {a['id']}: "
                f"{a.get('prioritaet')!r}"
            )

        beziehung = a.get("beziehung")
        if beziehung:
            if not isinstance(beziehung, (tuple, list)) or len(beziehung) != 2:
                raise ValueError(f"Ungültige Abhängigkeit für {a['id']}.")

            art, andere_id = beziehung
            if art not in {"nach", "vor"}:
                raise ValueError(f"Unbekannte Abhängigkeitsart: {art!r}")

            if andere_id not in bekannte_ids:
                raise ValueError(
                    f"Abhängigkeit verweist auf unbekannten Auftrag: "
                    f"{andere_id!r}"
                )


def _finde_block_start(vorgaenger, nachfolger, verfuegbar, fruehste, modus, plan, horizont_ende=None, minimiere_netz=False):
    """Findet einen zusammenhängenden Waschmaschinen-/Trockner-Block."""
    horizont_h = len(verfuegbar) / SEKUNDEN_PRO_STUNDE
    if horizont_ende is not None:
        horizont_h = min(horizont_h, float(horizont_ende))
    block_dauer = vorgaenger["dauer_h"] + nachfolger["dauer_h"]
    if fruehste + block_dauer > horizont_h + 1e-9:
        return None

    gesamt_wh = (vorgaenger["leistung_w"] * vorgaenger["dauer_h"]
                 + nachfolger["leistung_w"] * nachfolger["dauer_h"])
    kandidaten_block = kandidaten(vorgaenger, horizont_h - nachfolger["dauer_h"], fruehste)
    bewertet = []
    for start in kandidaten_block:
        dryer_start = start + vorgaenger["dauer_h"]
        if konflikte(vorgaenger, start, plan) or konflikte(nachfolger, dryer_start, plan):
            continue
        solar_wh = (solar_energie(start, vorgaenger["leistung_w"], vorgaenger["dauer_h"], verfuegbar)
                    + solar_energie(dryer_start, nachfolger["leistung_w"], nachfolger["dauer_h"], verfuegbar))
        if minimiere_netz and (gesamt_wh <= 0 or solar_wh / gesamt_wh + 1e-9 < MIN_SOLARANTEIL):
            continue
        bewertet.append((start, solar_wh))

    if not bewertet:
        return None
    if modus == "frueh":
        return min(bewertet, key=lambda x: x[0])
    heute = [(t, solar) for t, solar in bewertet if t < 24]
    morgen = [(t, solar) for t, solar in bewertet if t >= 24]
    for kandidat in heute:
        if gesamt_wh > 0 and kandidat[1] >= gesamt_wh - 1e-9:
            return kandidat
    bester_heute = max(heute, key=lambda x: x[1]) if heute else None
    bester_morgen = max(morgen, key=lambda x: x[1]) if morgen else None
    if bester_heute is None:
        return bester_morgen
    if bester_morgen is None or bester_morgen[1] <= bester_heute[1] * (1 + PROZENTANTEIL_BESSER):
        return bester_heute
    return bester_morgen


def plane(auftraege, prognose_wh, aktuelle_stunde=0, modus="solar", modus_netz="alle_platz", horizont_ende=None):

    # Effektive Kopien verwenden, damit gespeicherte Aufträge unverändert
    # bleiben und Abhängigkeiten immer Priorität/Wunschzeit der Waschmaschine
    # verwenden – auch bei älteren oder direkt geänderten Zuständen.
    auftraege = [dict(a) for a in auftraege]
    nach_vorgaenger = {
        a["id"]: a["beziehung"][1]
        for a in auftraege
        if a.get("beziehung") and a["beziehung"][0] == "nach"
    }
    auftrag_nach_id = {a["id"]: a for a in auftraege}
    for aid, vorgaenger_id in nach_vorgaenger.items():
        if vorgaenger_id in auftrag_nach_id:
            auftrag = auftrag_nach_id[aid]
            vorgaenger = auftrag_nach_id[vorgaenger_id]
            auftrag["prioritaet"] = vorgaenger.get("prioritaet", "normal")
            auftrag["wunschzeit_h"] = None
            auftrag["_direkt_nach_vorgaenger"] = True

    validiere_eingaben(auftraege, modus, modus_netz)
    verfuegbar = SolarRest.aus_stunden(prognose_wh)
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

    # Waschmaschine/Trockner-Abhängigkeiten als atomare Abfolge abbilden.
    block_nachfolger = {}
    block_vorgaenger = {}
    for trockner in auftraege:
        beziehung = trockner.get("beziehung")
        if (trockner.get("geraet") == "Trockner" and beziehung
                and beziehung[0] == "nach" and trockner.get("_direkt_nach_vorgaenger")):
            wasch = auftrag_nach_id.get(beziehung[1])
            if wasch and wasch.get("geraet") == "Waschmaschine":
                block_nachfolger[wasch["id"]] = trockner
                block_vorgaenger[trockner["id"]] = wasch["id"]

    offen = sorted(
        auftraege, key=lambda a: (
            PRIO_WERT[a.get("prioritaet", "normal")],
            a["dauer_h"],
            a["leistung_w"] * a["dauer_h"],
            a.get("wunschzeit_h") is None,
            a.get("wunschzeit_h") if a.get("wunschzeit_h") is not None else 0),
        )

    while offen:
        fortschritt = False

        for a in list(offen):
            if a not in offen:
                continue
            aid = a["id"]


            # Das abhängige Kind wird zusammen mit dem Vorgänger eingetragen.
            if aid in block_vorgaenger:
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

            
            dryer = block_nachfolger.get(aid)
            if dryer is not None and modus_netz == "wenig_netz":
                # Minimieren: die erlaubte Netzquote gilt über den Gesamtblock.
                block = _finde_block_start(
                    a, dryer, verfuegbar, frueheste, modus, plan,
                    horizont_ende, minimiere_netz=True)
                if block is None:
                    grund = "Waschmaschine+Trockner: kein Platz bei mindestens 80 % Solar"
                    for blockauftrag in (a, dryer):
                        plan[blockauftrag["id"]] = _leer(blockauftrag, grund)
                        ohne_platz.append((blockauftrag["id"], grund))
                        if blockauftrag in offen:
                            offen.remove(blockauftrag)
                    fortschritt = True
                    continue
                start, _solar_block = block
                solar = solar_energie(start, a["leistung_w"], a["dauer_h"], verfuegbar)
            else:
                # Bei Netzfreigabe bestimmt nur die Waschmaschine ihren Start.
                # Der Trockner bekommt exakt ihr Ende, nie einen eigenen Solar-Slot.
                start, solar = finde_besten_start(a, verfuegbar, frueheste, modus, plan, modus_netz, horizont_ende=horizont_ende)

            if start is None:
                if dryer is not None:
                    grund = "Waschmaschine+Trockner: kein Zeitfenster/Konflikt" if modus_netz == "alle_platz" else "Waschmaschine+Trockner: kein Platz bei mindestens 80 % Solar"
                    for blockauftrag in (a, dryer):
                        plan[blockauftrag["id"]] = _leer(blockauftrag, grund)
                        ohne_platz.append((blockauftrag["id"], grund))
                        if blockauftrag in offen:
                            offen.remove(blockauftrag)
                else:
                    if a.get("wunschzeit_h") is not None:
                        grund = "Wunschzeit nicht möglich (Konflikt)"
                    elif modus_netz == "wenig_netz":
                        grund = "zu wenig Solar"
                    else:
                        grund = "kein Zeitfenster/Konflikt"
                    plan[aid] = _leer(a, grund)
                    ohne_platz.append((aid, grund))
            else:
                dryer_start = start + a["dauer_h"]
                if dryer is not None and (
                    konflikte(dryer, dryer_start, plan)
                    or dryer_start + dryer["dauer_h"] > len(verfuegbar) / SEKUNDEN_PRO_STUNDE + 1e-9
                    or (horizont_ende is not None and dryer_start + dryer["dauer_h"] > float(horizont_ende) + 1e-9)
                ):
                    grund = "Waschmaschine+Trockner: kein Zeitfenster/Konflikt" if modus_netz == "alle_platz" else "Waschmaschine+Trockner: kein Platz bei mindestens 80 % Solar"
                    for blockauftrag in (a, dryer):
                        plan[blockauftrag["id"]] = _leer(blockauftrag, grund)
                        ohne_platz.append((blockauftrag["id"], grund))
                        if blockauftrag in offen:
                            offen.remove(blockauftrag)
                else:
                    abziehen(verfuegbar, start, a["leistung_w"], a["dauer_h"])
                    plan[aid] = _eintrag(a, start, solar)
                    if dryer is not None:
                        dryer_solar = solar_energie(dryer_start, dryer["leistung_w"], dryer["dauer_h"], verfuegbar)
                        abziehen(verfuegbar, dryer_start, dryer["leistung_w"], dryer["dauer_h"])
                        plan[dryer["id"]] = _eintrag(dryer, dryer_start, dryer_solar)
                        offen.remove(dryer)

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

    if isinstance(prognose_wh, SolarRest):
        prognose_stunden = prognose_wh.stundenwerte()
    else:
        prognose_stunden = prognose_wh

    erste_stunde = int(ab_stunde)

    for h_ in range(erste_stunde, len(prognose_stunden)):
        ok = prognose_stunden[h_] >= leistung_w * min_solaranteil

        if ok and start is None:
            start = max(float(h_), ab_stunde)

        elif not ok and start is not None:
            if h_ > start:
                fenster.append((start, float(h_), h_ - start))
            start = None

    if start is not None and len(prognose_stunden) > start:
        ende = float(len(prognose_stunden))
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