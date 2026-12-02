"""
Zusätzliche Szenario- und Regressionstests für den Solar-Planer.

Voraussetzungen:
    pip install pytest

Aus dem Projektordner starten:
    python test_app_szenarien.py

Oder:
    python -m pytest -q

Der Lauf ist offline: externe APIs werden gemockt oder gar nicht aufgerufen.
Tests, die einen aktuell vermuteten Fehler nachweisen, sind NICHT als xfail
markiert – sie sollen rot werden, bis der Fehler behoben ist.

Hinweis:
    Das ergänzt test_planer_simulation.py. Einen echten Browser-/Streamlit-
    End-to-End-Test sowie Tests mit echten Wetter-/Home-Assistant-Konten
    enthält es absichtlich nicht.
"""

from __future__ import annotations

from pathlib import Path
import math

import pytest

from planer import (
    MIN_SOLARANTEIL,
    SolarRest,
    abziehen,
    erstelle_auftrag,
    finde_besten_start,
    finde_fenster,
    konflikte,
    plane,
    solar_energie,
)
from geraete import GERAETE


KLEIN = "Kleines Feld (14,5 cm)"


def job(geraet="Staubsauger", programm="Max", nummer=1, dauer=1.0, **kwargs):
    return erstelle_auftrag(
        geraet, programm, nummer, dauer_h=dauer, **kwargs
    )


# ---------------------------------------------------------------------------
# Energie-/Prognose-Randfälle
# ---------------------------------------------------------------------------

def test_solarrest_behandelt_negative_und_unendliche_prognose_als_null():
    rest = SolarRest.aus_stunden([500, -50, float("nan"), float("inf")])
    assert rest.stundenwerte() == pytest.approx([500, 0, 0, 0])


def test_teil_stunde_solarenergie_wird_zeitanteilig_berechnet():
    rest = SolarRest.aus_stunden([100])
    assert solar_energie(0, 300, 1 / 6, rest) == pytest.approx(100 / 6)


def test_solarenergie_ist_nach_abziehen_nicht_mehr_verfuegbar():
    rest = SolarRest.aus_stunden([1000])
    abziehen(rest, 0, 500, 1)
    assert solar_energie(0, 500, 1, rest) == pytest.approx(500)
    assert rest.stundenwerte()[0] == pytest.approx(500)


def test_fenstersuche_beachtet_startzeit_innerhalb_einer_stunde():
    fenster = finde_fenster(
        leistung_w=500,
        prognose_wh=[0, 1000, 1000],
        ab_stunde=1.5,
        min_solaranteil=0.8,
    )
    assert fenster
    assert fenster[0][0] == pytest.approx(1.5)


def test_leere_prognose_ergibt_keinen_slot():
    a = job()
    plan, ohne, rest = plane(
        [a], [], aktuelle_stunde=0, modus="frueh", modus_netz="alle_platz"
    )
    assert plan[a["id"]]["start_h"] is None
    assert ohne
    assert rest.stundenwerte() == []


# ---------------------------------------------------------------------------
# Planer: Eingabevalidierung und Zeitgrenzen
# Die folgenden Tests sollen Fehler sichtbar machen, falls der Planer
# ungültige Aufträge still akzeptiert.
# ---------------------------------------------------------------------------

@pytest.mark.parametrize("dauer", [0, -0.5, float("nan"), float("inf")])
def test_ungueltige_dauer_wird_abgewiesen(dauer):
    a = job(dauer=dauer)
    with pytest.raises((ValueError, TypeError)):
        plane([a], [1000] * 48, aktuelle_stunde=8)


def test_fehlende_abhaengigkeit_wird_abgewiesen():
    a = job()
    a["beziehung"] = ("nach", "ID_DIE_ES_NICHT_GIBT")

    with pytest.raises(ValueError, match="unbekannten Auftrag"):
        plane(
            [a], [1000] * 48, aktuelle_stunde=8,
            modus="frueh", modus_netz="alle_platz",
        )


def test_doppelte_auftrags_ids_werden_abgewiesen():
    a = job(nummer=1)
    b = job(nummer=1)
    with pytest.raises((ValueError, KeyError)):
        plane([a, b], [1000] * 48, aktuelle_stunde=8)


@pytest.mark.parametrize("modus", ["unbekannt", None])
def test_unbekannter_planungsmodus_wird_abgewiesen(modus):
    a = job()
    with pytest.raises((ValueError, KeyError)):
        plane([a], [1000] * 48, aktuelle_stunde=8, modus=modus)


def test_plan_startet_nicht_vor_aktueller_zeit_mit_wunschzeit():
    # Rundet der Wunschzeit-Zweig die früheste Zeit auf die nächste Minute
    # statt auf die nächste Minute AUF, könnte der Start zu früh liegen.
    a = job(wunschzeit_h=8.0)
    plan, _, _ = plane(
        [a], [1000] * 48, aktuelle_stunde=8.01,
        modus="frueh", modus_netz="alle_platz",
    )
    assert plan[a["id"]]["start_h"] >= 8.01


def test_auftrag_passt_nicht_in_kurzen_horizont():
    a = erstelle_auftrag(
        "Waschmaschine", "Baumwolle Eco 60 °C (8 kg)", 1
    )
    plan, ohne, _ = plane(
        [a], [1000] * 2, aktuelle_stunde=0,
        modus="frueh", modus_netz="alle_platz",
    )
    assert plan[a["id"]]["start_h"] is None
    assert ohne


def test_wenig_netz_akzeptiert_exakt_die_solar_mindestschwelle():
    a = job()
    leistung = a["leistung_w"]
    plan, ohne, _ = plane(
        [a], [leistung * MIN_SOLARANTEIL] * 48,
        aktuelle_stunde=8, modus="frueh", modus_netz="wenig_netz",
    )
    assert plan[a["id"]]["start_h"] is not None
    assert not ohne


def test_wenig_netz_lehnt_niedrige_prioritaet_unter_schwelle_ab():
    a = job(prioritaet="normal")
    plan, ohne, _ = plane(
        [a], [0] * 48, aktuelle_stunde=8,
        modus="frueh", modus_netz="wenig_netz",
    )
    assert plan[a["id"]]["start_h"] is None
    assert ohne


def test_hohe_prioritaet_darf_im_wenig_netz_modus_trotzdem_laufen():
    a = job(prioritaet="hoch")
    plan, _, _ = plane(
        [a], [0] * 48, aktuelle_stunde=8,
        modus="frueh", modus_netz="wenig_netz",
    )
    assert plan[a["id"]]["start_h"] is not None
    assert plan[a["id"]]["netz_wh"] == pytest.approx(
        plan[a["id"]]["gesamt_wh"]
    )


# ---------------------------------------------------------------------------
# Gerätekonflikte und Kapazitäten
# ---------------------------------------------------------------------------

def _eintrag(geraet, programm, start=10.0, ende=12.0):
    return {
        "geraet": geraet, "programm": programm,
        "start_h": start, "ende_h": ende,
    }


def test_aufeinanderfolgende_auftraege_ohne_ueberlappung_sind_erlaubt():
    a = {"geraet": "PC", "programm": "Gaming", "dauer_h": 1}
    plan = {"pc": _eintrag("PC", "Gaming", 9, 10)}
    assert not konflikte(a, 10, plan)


def test_pc_und_staubsauger_duerfen_nicht_parallel_laufen():
    a = {"geraet": "PC", "programm": "Gaming", "dauer_h": 1}
    plan = {"sauger": _eintrag("Staubsauger", "Max", 10, 11)}
    assert konflikte(a, 10.5, plan)


def test_kaffeemaschine_ueberlappt_erlaubterweise_mit_anderen_geraeten():
    a = {
        "geraet": "Kaffeemaschine",
        "programm": "Espresso",
        "dauer_h": GERAETE["Kaffeemaschine"]["programme"]["Espresso"]["dauer_h"],
    }
    plan = {"pc": _eintrag("PC", "Gaming", 10, 11)}
    assert not konflikte(a, 10, plan)


def test_kapazitaet_kleines_kochfeld_wird_eingehalten():
    a = {"geraet": "Kochherd", "programm": KLEIN, "dauer_h": 1}
    plan = {
        "k1": _eintrag("Kochherd", KLEIN, 10, 12),
        "k2": _eintrag("Kochherd", KLEIN, 10, 12),
    }
    assert konflikte(a, 10, plan)


# ---------------------------------------------------------------------------
# Prognose: Offline-Mocks, keine echten API-Aufrufe
# ---------------------------------------------------------------------------

def test_prognose_clipt_negative_vorhersage_auf_null(monkeypatch):
    pytest.importorskip("pvlib")
    import prognose

    class Modell:
        def predict(self, X):
            return [-25.0] * len(X)

    monkeypatch.setattr(
        prognose, "lade_modell",
        lambda: (Modell(), ["temp_2m", "Stunde", "sonnen_azimuth",
                            "sonnen_elevation"]),
    )
    monkeypatch.setattr(
        prognose, "hole_wetterdaten",
        lambda tage: __import__("pandas").DataFrame({
            "Uhrzeit": __import__("pandas").to_datetime(
                ["2026-06-01 10:00", "2026-06-01 11:00"]
            ),
            "temp_2m": [20.0, 21.0],
        }),
    )

    df = prognose.berechne_prognose(tage=1)
    assert len(df) == 2
    assert (df["leistung_prognose"] == 0).all()


def test_prognose_meldet_fehlende_wetter_features(monkeypatch):
    pytest.importorskip("pvlib")
    import prognose
    import pandas as pd

    class Modell:
        def predict(self, X):
            return [1.0] * len(X)

    monkeypatch.setattr(
        prognose, "lade_modell",
        lambda: (Modell(), ["temperatur_die_es_nicht_gibt"]),
    )
    monkeypatch.setattr(
        prognose, "hole_wetterdaten",
        lambda tage: pd.DataFrame({
            "Uhrzeit": pd.to_datetime(["2026-06-01 10:00"]),
            "temp_2m": [20.0],
        }),
    )

    with pytest.raises(ValueError, match="Fehlende Wetter-Features"):
        prognose.berechne_prognose(tage=1)


def test_modell_skaliert_muss_zur_app_konfiguration_passen(tmp_path):
    import pickle
    import prognose
    from solar_konfiguration import SOLAR_SKALIERUNG

    pfad = tmp_path / "modell.pkl"
    with pfad.open("wb") as f:
        pickle.dump({
            "modell": object(),
            "features": [],
            "solar_skalierung": SOLAR_SKALIERUNG + 1,
        }, f)

    with pytest.raises(ValueError, match="Skalierung"):
        prognose.lade_modell(str(pfad))


# ---------------------------------------------------------------------------
# Home Assistant: nur gemockte HTTP-Antworten
# ---------------------------------------------------------------------------

def test_homeassistant_unavailable_sensor_gibt_none_zurueck(monkeypatch):
    pytest.importorskip("requests")
    pytest.importorskip("dotenv")
    import homeassistant_api as ha

    class Antwort:
        def raise_for_status(self):
            pass
        def json(self):
            return {"state": "unavailable", "last_changed": "2026-01-01T10:00:00Z"}

    monkeypatch.setattr(ha.requests, "get", lambda *a, **k: Antwort())
    assert ha.hole_aktuelle_leistung() is None


def test_homeassistant_verbindungsfehler_gibt_none_zurueck(monkeypatch):
    requests = pytest.importorskip("requests")
    pytest.importorskip("dotenv")
    import homeassistant_api as ha

    def fehler(*args, **kwargs):
        raise requests.RequestException("simulierter Offline-Test")

    monkeypatch.setattr(ha.requests, "get", fehler)
    assert ha.hole_aktuelle_leistung() is None


# ---------------------------------------------------------------------------
# Einfache Vertragsprüfungen für Gerätekonfiguration
# ---------------------------------------------------------------------------

def test_alle_geraeteprogramme_haben_gueltige_parameter():
    assert GERAETE
    for geraet, info in GERAETE.items():
        assert info["typ"] in {"fix", "variabel", "kurz"}
        assert info["programme"]
        for programm, p in info["programme"].items():
            assert isinstance(p, dict), (geraet, programm)
            if info["typ"] == "fix":
                assert p["kwh"] > 0, (geraet, programm)
                assert p["dauer_h"] > 0, (geraet, programm)
            else:
                assert p["leistung_w"] > 0, (geraet, programm)


if __name__ == "__main__":
    import pytest
    raise SystemExit(pytest.main(["-q", str(Path(__file__).parent)]))
