"""
Deterministische Simulationstests für den Solar-Planer.

Aus dem Projekt-Hauptverzeichnis starten:
    python simulation_tests.py

Es werden keine Live-APIs aufgerufen. Die Tests verwenden synthetische
Solarprognosen und temporäre Dateien. Fehler zeigen auf konkrete
Planungs-/Persistenzfälle, die geprüft werden sollten.
"""

import math
import random
import tempfile
import unittest
from datetime import datetime
from pathlib import Path
from unittest.mock import patch
from zoneinfo import ZoneInfo

import plan_speicher
from planer import (
    MIN_SOLARANTEIL,
    SolarRest,
    abziehen,
    erstelle_auftrag,
    finde_fenster,
    konflikte,
    plane,
    solar_energie,
)


class SolarRestTests(unittest.TestCase):
    def test_solarenergie_und_abziehen_ueber_stundengrenze(self):
        rest = SolarRest.aus_stunden([1000, 1000])
        # 500 W während 2 Stunden verbrauchen 1000 Wh Solarenergie.
        self.assertAlmostEqual(solar_energie(0, 500, 2, rest), 1000, places=5)
        abziehen(rest, 0, 500, 2)
        # Nach dem Abziehen bleiben 500 W Solarleistung übrig.
        self.assertAlmostEqual(solar_energie(0, 500, 2, rest), 1000, places=5)
        self.assertAlmostEqual(solar_energie(0, 500, 1, rest), 500, places=5)

    def test_prognosewerte_negativ_nan_und_unendlich(self):
        rest = SolarRest.aus_stunden([100, -5, float("nan"), float("inf")])
        stunden = rest.stundenwerte()
        self.assertEqual(len(stunden), 4)
        self.assertAlmostEqual(stunden[0], 100)
        self.assertEqual(stunden[1:], [0, 0, 0])

    def test_ungueltiger_container_wird_abgewiesen(self):
        with self.assertRaises(TypeError):
            solar_energie(0, 100, 1, [1000])
        with self.assertRaises(TypeError):
            abziehen([1000], 0, 100, 1)


class PlanerTests(unittest.TestCase):
    def auftrag(self, geraet="PC", programm="Gaming", nr=1, dauer=1.0,
                prioritaet="normal", wunsch=None, beziehung=None):
        return erstelle_auftrag(
            geraet, programm, nr, dauer_h=dauer,
            prioritaet=prioritaet, wunschzeit_h=wunsch,
            beziehung=beziehung,
        )

    def test_leere_liste_ergibt_leeren_plan(self):
        plan, ohne, rest = plane([], [0, 1000], horizont_ende=2)
        self.assertEqual(plan, {})
        self.assertEqual(ohne, [])
        self.assertIsInstance(rest, SolarRest)

    def test_eingaben_und_modikombinationen(self):
        # Alle vier Kombinationen der beiden UI-Modi müssen ausführbar sein.
        job = self.auftrag()
        for modus in ("solar", "frueh"):
            for netz in ("wenig_netz", "alle_platz"):
                with self.subTest(modus=modus, netz=netz):
                    plan, _, _ = plane(
                        [job], [0, 0, 1000, 1000, 0, 0],
                        modus=modus, modus_netz=netz, horizont_ende=6,
                    )
                    self.assertIn(job["id"], plan)

    def test_unbekannte_modi_und_doppelte_ids_werden_abgewiesen(self):
        job = self.auftrag()
        with self.assertRaises(ValueError):
            plane([job], [1000], modus="zufall")
        with self.assertRaises(ValueError):
            plane([job], [1000], modus_netz="manchmal")
        with self.assertRaises(ValueError):
            plane([job, dict(job)], [1000])

    def test_ungueltige_dauer_und_leistung_werden_abgewiesen(self):
        for feld, wert in (("dauer_h", 0), ("dauer_h", float("nan")),
                           ("leistung_w", -1), ("leistung_w", float("inf"))):
            job = self.auftrag()
            job[feld] = wert
            with self.subTest(feld=feld, wert=wert):
                with self.assertRaises(ValueError):
                    plane([job], [1000])

    def test_wenig_netz_laesst_normalen_auftrag_bei_zu_wenig_solar_offen(self):
        job = self.auftrag(dauer=1, prioritaet="normal")
        plan, ohne, _ = plane(
            [job], [100] * 4, modus_netz="wenig_netz", horizont_ende=4
        )
        self.assertIsNone(plan[job["id"]]["start_h"])
        self.assertTrue(ohne)

    def test_hohe_prioritaet_darf_solar_schwelle_unterschreiten(self):
        job = self.auftrag(dauer=1, prioritaet="hoch")
        plan, _, _ = plane(
            [job], [100] * 4, modus_netz="wenig_netz", horizont_ende=4
        )
        self.assertIsNotNone(plan[job["id"]]["start_h"])
        self.assertLess(plan[job["id"]]["solaranteil"], MIN_SOLARANTEIL)

    def test_netzzulassen_plant_auch_bei_null_solar(self):
        job = self.auftrag(dauer=1)
        plan, ohne, _ = plane(
            [job], [0] * 4, modus_netz="alle_platz", horizont_ende=4
        )
        self.assertIsNotNone(plan[job["id"]]["start_h"])
        self.assertEqual(plan[job["id"]]["solar_wh"], 0)
        self.assertGreater(plan[job["id"]]["netz_wh"], 0)
        self.assertEqual(ohne, [])

    def test_zeitfenster_und_horizontgrenze(self):
        job = self.auftrag(dauer=1)
        plan, _, _ = plane(
            [job], [1000] * 8, aktuelle_stunde=2,
            modus_netz="alle_platz", horizont_ende=4,
        )
        eintrag = plan[job["id"]]
        self.assertGreaterEqual(eintrag["start_h"], 2)
        self.assertLessEqual(eintrag["ende_h"], 4)

    def test_wunschzeit_bleibt_im_toleranzbereich(self):
        job = self.auftrag(dauer=0.5, wunsch=3)
        plan, _, _ = plane(
            [job], [1000] * 8, modus="frueh",
            modus_netz="alle_platz", horizont_ende=8,
        )
        self.assertIsNotNone(plan[job["id"]]["start_h"])
        self.assertLessEqual(abs(plan[job["id"]]["start_h"] - 3), 0.5 + 1e-9)

    def test_abhaengigkeit_waschmaschine_vor_trockner_auch_beim_uebergeben(self):
        w = erstelle_auftrag(
            "Waschmaschine", "Express 20 40 °C (3,5 kg)", 1
        )
        t = erstelle_auftrag(
            "Trockner", "Finish Wolle 1000 U/min", 1,
            beziehung=("nach", w["id"]),
        )
        plan, _, _ = plane(
            [t, w], [10000] * 24, modus_netz="alle_platz",
            horizont_ende=24,
        )
        self.assertIsNotNone(plan[w["id"]]["start_h"])
        self.assertIsNotNone(plan[t["id"]]["start_h"])
        self.assertGreaterEqual(
            plan[t["id"]]["start_h"], plan[w["id"]]["ende_h"] - 1e-9
        )

    def test_abhaengigkeitszyklus_wird_sicher_nicht_eingeplant(self):
        a = self.auftrag(nr=1, beziehung=("nach", "PC_2"))
        b = self.auftrag(nr=2, beziehung=("nach", "PC_1"))
        plan, ohne, _ = plane([a, b], [1000] * 8, horizont_ende=8)
        self.assertIsNone(plan["PC_1"]["start_h"])
        self.assertIsNone(plan["PC_2"]["start_h"])
        self.assertEqual(len(ohne), 2)

    def test_konfliktgruppen_und_herd_kapazitaet(self):
        pc = self.auftrag("PC", "Gaming", 1, 1)
        sauger = self.auftrag("Staubsauger", "Med", 1, 1)
        pc_e = {"geraet": "PC", "programm": "Gaming",
                "start_h": 2, "ende_h": 3}
        self.assertTrue(konflikte(sauger, 2, {"pc": pc_e}))

        herd1 = self.auftrag("Kochherd", "Kleines Feld (14,5 cm)", 1, 1)
        herd2 = self.auftrag("Kochherd", "Kleines Feld (14,5 cm)", 2, 1)
        herd3 = self.auftrag("Kochherd", "Kleines Feld (14,5 cm)", 3, 1)
        belegt = {
            "h1": {"geraet": "Kochherd",
                   "programm": herd1["programm"], "start_h": 2, "ende_h": 3},
            "h2": {"geraet": "Kochherd",
                   "programm": herd2["programm"], "start_h": 2, "ende_h": 3},
        }
        self.assertFalse(konflikte(herd2, 2, {"h1": belegt["h1"]}))
        self.assertTrue(konflikte(herd3, 2, belegt))

    def test_beruehrende_intervalle_sind_keine_ueberlappung(self):
        job = self.auftrag("PC", "Gaming", 2, 1)
        belegt = {"vorher": {"geraet": "PC", "programm": "Gaming",
                             "start_h": 1, "ende_h": 2}}
        self.assertFalse(konflikte(job, 2, belegt))

    def test_fenstersuche_beachtet_schwelle_und_startzeit(self):
        fenster = finde_fenster(
            1000, [0, 1000, 1200, 0, 1000, 1000],
            ab_stunde=1.5, min_solaranteil=0.8,
        )
        self.assertEqual(fenster[0], (4.0, 6.0, 2.0))  # längstes zuerst
        self.assertEqual(fenster[1], (1.5, 3.0, 1.5))

    def test_planinvarianten_bei_deterministischen_zufallsfaellen(self):
        rng = random.Random(20260417)
        geraete = [
            ("PC", "Gaming"),
            ("Staubsauger", "Med"),
            ("Kochherd", "Kleines Feld (14,5 cm)"),
        ]
        for fall in range(24):
            jobs = []
            for nr in range(rng.randint(1, 5)):
                g, p = rng.choice(geraete)
                jobs.append(self.auftrag(
                    g, p, nr + 1, rng.choice([0.25, 0.5, 1.0]),
                    prioritaet=rng.choice(["hoch", "normal", "niedrig"]),
                ))
            forecast = [rng.choice([0, 100, 500, 1200, 2500])
                        for _ in range(8)]
            modus = rng.choice(["solar", "frueh"])
            netz = rng.choice(["wenig_netz", "alle_platz"])

            with self.subTest(fall=fall, modus=modus, netz=netz):
                plan, _, _ = plane(
                    jobs, forecast, modus=modus, modus_netz=netz,
                    horizont_ende=8,
                )
                belegt = {}
                for aid, entry in sorted(
                    plan.items(),
                    key=lambda pair: (
                        pair[1]["start_h"] is None,
                        pair[1]["start_h"] or 0,
                    ),
                ):
                    if entry["start_h"] is None:
                        continue
                    self.assertGreaterEqual(entry["start_h"], -1e-9)
                    self.assertLessEqual(entry["ende_h"], 8 + 1e-9)
                    self.assertGreater(entry["ende_h"], entry["start_h"])
                    self.assertGreaterEqual(entry["solar_wh"], -1e-8)
                    self.assertGreaterEqual(entry["netz_wh"], -1e-8)
                    self.assertLessEqual(
                        entry["solar_wh"], entry["gesamt_wh"] + 1e-6
                    )
                    candidate = {
                        "geraet": entry["geraet"],
                        "programm": entry["programm"],
                        "dauer_h": entry["ende_h"] - entry["start_h"],
                    }
                    self.assertFalse(konflikte(candidate, entry["start_h"], belegt))
                    belegt[aid] = entry


class PersistenzTests(unittest.TestCase):
    def test_speichern_und_laden(self):
        with tempfile.TemporaryDirectory() as temp:
            pfad = Path(temp) / "plan.json"
            daten = {
                "auftraege": [{"id": "PC_1"}],
                "fenster_geraete": [],
                "geplanter_plan": [],
                "modus": "frueh",
                "modus_netz": "alle_platz",
            }
            with patch.object(plan_speicher, "PLAN_DATEI", pfad):
                plan_speicher.speichere_zustand(daten)
                geladen = plan_speicher.lade_zustand()
            self.assertEqual(geladen["auftraege"], daten["auftraege"])
            self.assertEqual(geladen["modus"], "frueh")
            self.assertEqual(geladen["modus_netz"], "alle_platz")

    def test_fehlende_oder_beschaedigte_datei_gibt_standardwerte(self):
        with tempfile.TemporaryDirectory() as temp:
            pfad = Path(temp) / "plan.json"
            with patch.object(plan_speicher, "PLAN_DATEI", pfad):
                self.assertEqual(plan_speicher.lade_zustand()["auftraege"], [])
                pfad.write_text("{ kaputt", encoding="utf-8")
                self.assertEqual(plan_speicher.lade_zustand()["modus"], "solar")

    def test_abgeschlossene_auftraege_werden_entfernt_laufende_bleiben(self):
        zone = ZoneInfo("Europe/Zurich")
        jetzt = datetime(2026, 4, 17, 12, 0, tzinfo=zone)
        daten = {
            "auftraege": [{"id": "PC_1"}, {"id": "PC_2"}],
            "fenster_geraete": [],
            "geplanter_plan": [
                {"id": "PC_1", "start_at": "2026-04-17T09:00:00+02:00",
                 "end_at": "2026-04-17T10:00:00+02:00"},
                {"id": "PC_2", "start_at": "2026-04-17T11:30:00+02:00",
                 "end_at": "2026-04-17T12:30:00+02:00"},
            ],
            "modus": "solar",
            "modus_netz": "wenig_netz",
        }
        with tempfile.TemporaryDirectory() as temp:
            pfad = Path(temp) / "plan.json"
            with patch.object(plan_speicher, "PLAN_DATEI", pfad), \
                 patch.object(plan_speicher, "_jetzt", return_value=jetzt):
                plan_speicher.speichere_zustand(daten)
                geladen = plan_speicher.lade_zustand()
        self.assertEqual([a["id"] for a in geladen["auftraege"]], ["PC_2"])
        self.assertEqual([p["id"] for p in geladen["geplanter_plan"]], ["PC_2"])


if __name__ == "__main__":
    unittest.main(verbosity=2)
