import json
import os
from datetime import datetime
from pathlib import Path
from zoneinfo import ZoneInfo

PLAN_DATEI = Path("plan.json")
ZONE = ZoneInfo("Europe/Zurich")


def _jetzt():
    return datetime.now(ZONE)


def _zeitpunkt(text):
    """Liest ISO-Zeitstempel und ergänzt bei Bedarf die lokale Zeitzone."""
    zeit = datetime.fromisoformat(text)
    if zeit.tzinfo is None:
        zeit = zeit.replace(tzinfo=ZONE)
    return zeit.astimezone(ZONE)


def lade_zustand():
    standard = {
        "auftraege": [],
        "fenster_geraete": [],
        "geplanter_plan": [],
        "modus": "solar",
        "modus_netz": "wenig_netz",
    }

    if not PLAN_DATEI.exists():
        return standard

    try:
        with PLAN_DATEI.open("r", encoding="utf-8") as datei:
            daten = json.load(datei)
    except (OSError, json.JSONDecodeError):
        return standard

    # Alte oder unvollständige Dateien verträglich behandeln.
    for schluessel, standardwert in standard.items():
        daten.setdefault(schluessel, standardwert)

    jetzt = _jetzt()
    abgeschlossene_ids = set()
    verbleibender_plan = []

    for eintrag in daten["geplanter_plan"]:
        try:
            ende = _zeitpunkt(eintrag["end_at"])
        except (KeyError, TypeError, ValueError):
            # Eintrag bei unbekannter Endzeit sicherheitshalber behalten.
            verbleibender_plan.append(eintrag)
            continue

        if ende <= jetzt:
            abgeschlossene_ids.add(eintrag.get("id"))
        else:
            # Zukünftige und gerade laufende Geräte bleiben erhalten.
            verbleibender_plan.append(eintrag)

    daten["geplanter_plan"] = verbleibender_plan

    # Auch die zugehörigen Aufträge aus den Eingabelisten entfernen.
    daten["auftraege"] = [
        a for a in daten["auftraege"]
        if a.get("id") not in abgeschlossene_ids
    ]
    daten["fenster_geraete"] = [
        a for a in daten["fenster_geraete"]
        if a.get("id") not in abgeschlossene_ids
    ]

    aktive_ids = {
        a.get("id")
        for a in daten["auftraege"] + daten["fenster_geraete"]
    }

    daten["geplanter_plan"] = [
        eintrag
        for eintrag in daten["geplanter_plan"]
        if eintrag.get("id") in aktive_ids
    ]

    return daten


def speichere_zustand(daten):
    PLAN_DATEI.parent.mkdir(parents=True, exist_ok=True)

    # Direkt schreiben, statt die Datei mit os.replace umzubenennen.
    with PLAN_DATEI.open("w", encoding="utf-8") as datei:
        json.dump(daten, datei, ensure_ascii=False, indent=2)