"""
Simulationstests fuer planer.py und geraete.py.

Datei neben planer.py und geraete.py ablegen.
Aus dem Projektordner starten:
    python -m pytest src/test_planer_simulation.py -q

Die mit xfail markierten Tests dokumentieren erwartete Randfallprobleme,
die der aktuelle Planer noch nicht korrekt behandelt.
"""

import random

import pytest

from geraete import GERAETE
from planer import (
    MIN_SOLARANTEIL,
    abziehen,
    erstelle_auftrag,
    finde_besten_start,
    finde_fenster,
    konflikte,
    plane,
    solar_energie,
    verbrauch_pro_stunde,
    SolarRest,
)


KLEIN = "Kleines Feld (14,5 cm)"
MITTEL = "Mittleres Feld (18 cm)"
GROSS = "Grosses Feld (21 cm)"


def eintrag(geraet, programm, start=10.0, ende=12.0):
    """Minimaler bestehender Planeintrag fuer Konflikttests."""
    return {
        "geraet": geraet,
        "programm": programm,
        "start_h": start,
        "ende_h": ende,
    }


def auftrag(geraet, programm, nummer, dauer_h=None, **kwargs):
    """Legt einen Auftrag mit der echten Geraetekonfiguration an."""
    return erstelle_auftrag(
        geraet,
        programm,
        nummer,
        dauer_h=dauer_h,
        **kwargs,
    )


# ---------------------------------------------------------------------------
# Energie- und Stundenberechnungen
# ---------------------------------------------------------------------------

def test_verbrauch_ueber_stundengrenze_wird_aufgeteilt():
    # 30 Minuten mit 1200 W: je 300 Wh in Stunde 0 und Stunde 1.
    assert verbrauch_pro_stunde(0.75, 1200, 0.5) == [
        (0, pytest.approx(300.0)),
        (1, pytest.approx(300.0)),
    ]


def test_solarenergie_begrenzt_sich_pro_stundenblock():
    rest = SolarRest.aus_stunden([500.0, 200.0])
    solar = solar_energie(0.75, 1200, 0.5, rest)
    assert solar == pytest.approx(175.0)


def test_abziehen_zieht_verbrauch_von_restsolar_ab():
    rest = SolarRest.aus_stunden([500.0, 200.0])
    abziehen(rest, 0.75, 1200, 0.5)
    assert rest.stundenwerte() == pytest.approx([375.0, 150.0])


@pytest.mark.xfail(
    strict=False,
    reason=(
        "Bekannter Modellrandfall: Solarenergie einer Teilstunde wird derzeit "
        "mit der Energie der gesamten Stundenprognose verglichen."
    ),
)
def test_solarenergie_einer_zehnminutenphase_skaliert_zeitanteilig():
    # Bei 100 W mittlerer Solarleistung sind in 10 Minuten rund 16.67 Wh da.
    # Der aktuelle Code kann hier bis zu 50 Wh anrechnen.
    rest = SolarRest.aus_stunden([100.0])
    solar = solar_energie(0.0, 300, 1 / 6, rest)
    assert solar == pytest.approx(100.0 / 6.0)


# ---------------------------------------------------------------------------
# Kochfelder, Exklusivitaet und Parallelitaet
# ---------------------------------------------------------------------------

def test_vier_kochfelder_duerfen_parallel_laufen():
    plan = {
        "klein_1": eintrag("Kochherd", KLEIN),
        "mittel_1": eintrag("Kochherd", MITTEL),
        "gross_1": eintrag("Kochherd", GROSS),
    }
    zweites_kleines_feld = {
        "geraet": "Kochherd",
        "programm": KLEIN,
        "dauer_h": 1.0,
    }
    assert not konflikte(zweites_kleines_feld, 10.0, plan)


def test_fuenftes_kochfeld_wird_abgelehnt():
    plan = {
        "klein_1": eintrag("Kochherd", KLEIN),
        "klein_2": eintrag("Kochherd", KLEIN),
        "mittel_1": eintrag("Kochherd", MITTEL),
        "gross_1": eintrag("Kochherd", GROSS),
    }
    weiteres_kleines_feld = {
        "geraet": "Kochherd",
        "programm": KLEIN,
        "dauer_h": 1.0,
    }
    assert konflikte(weiteres_kleines_feld, 10.0, plan)


@pytest.mark.parametrize(
    "geraet,programm",
    [
        ("PC", "Gaming"),
        ("Staubsauger", "Max"),
        ("Kochherd", KLEIN),
    ],
)
def test_pc_staubsauger_und_kochen_sind_gegenseitig_exklusiv(
    geraet, programm
):
    gruppe = [
        ("PC", "Gaming"),
        ("Staubsauger", "Max"),
        ("Kochherd", KLEIN),
    ]

    for anderes_geraet, anderes_programm in gruppe:
        if (geraet, programm) == (anderes_geraet, anderes_programm):
            continue

        plan = {
            "bestehend": eintrag(anderes_geraet, anderes_programm)
        }
        neu = {
            "geraet": geraet,
            "programm": programm,
            "dauer_h": 1.0,
        }
        assert konflikte(neu, 10.0, plan)


@pytest.mark.parametrize(
    "geraet,programm",
    [
        ("Geschirrspüler", "Spar"),
        ("Waschmaschine", "Baumwolle Eco 40 °C (4 kg)"),
        ("Trockner", "Pflegeleicht schranktrocken 1200 U/min"),
    ],
)
def test_normale_geraete_duerfen_parallel_zum_pc_laufen(geraet, programm):
    plan = {"pc": eintrag("PC", "Gaming")}
    neu = {
        "geraet": geraet,
        "programm": programm,
        "dauer_h": 1.0,
    }
    assert not konflikte(neu, 10.0, plan)


def test_zwei_auftraege_desselben_pc_programms_ueberlappen_nicht():
    plan = {"pc_1": eintrag("PC", "Gaming")}
    neu = {"geraet": "PC", "programm": "Gaming", "dauer_h": 1.0}
    assert konflikte(neu, 10.0, plan)


def test_kaffeemaschine_ignoriert_ueberlappungen_wie_konfiguriert():
    plan = {"pc": eintrag("PC", "Gaming")}
    espresso = {
        "geraet": "Kaffeemaschine",
        "programm": "Espresso",
        "dauer_h": GERAETE["Kaffeemaschine"]["programme"]["Espresso"]["dauer_h"],
    }
    assert not konflikte(espresso, 10.0, plan)


# ---------------------------------------------------------------------------
# Modi, Solar-Schwelle, Prioritaet und Wunschzeit
# ---------------------------------------------------------------------------

@pytest.mark.parametrize("modus", ["frueh", "solar"])
@pytest.mark.parametrize("modus_netz", ["alle_platz", "wenig_netz"])
@pytest.mark.parametrize("prioritaet", ["hoch", "normal", "niedrig"])
@pytest.mark.parametrize("solar_w", [0.0, 300.0, 500.0])
def test_moduskombinationen_platzieren_auftrag_nach_regeln(
    modus, modus_netz, prioritaet, solar_w
):
    job = auftrag(
        "Staubsauger",
        "Max",
        1,
        dauer_h=1.0,
        prioritaet=prioritaet,
    )
    plan, ohne, _ = plane(
        [job],
        [solar_w] * 48,
        aktuelle_stunde=8.0,
        modus=modus,
        modus_netz=modus_netz,
    )

    platziert = plan[job["id"]]["start_h"] is not None
    solar_reicht = solar_w >= 480.0 * MIN_SOLARANTEIL
    erwartet = (
        modus_netz == "alle_platz"
        or solar_reicht
        or prioritaet == "hoch"
    )

    assert platziert is erwartet
    assert bool(ohne) is (not erwartet)


def test_wenig_netz_akzeptiert_genau_die_mindestschwelle():
    job = auftrag("Staubsauger", "Max", 1, dauer_h=1.0)
    prognose = [480.0 * MIN_SOLARANTEIL] * 48

    plan, ohne, _ = plane(
        [job],
        prognose,
        aktuelle_stunde=8.0,
        modus="frueh",
        modus_netz="wenig_netz",
    )

    assert plan[job["id"]]["start_h"] is not None
    assert not ohne


def test_plan_beginnt_nicht_vor_aktueller_zeit():
    job = auftrag("Staubsauger", "Max", 1, dauer_h=1.0)
    plan, _, _ = plane(
        [job],
        [1000.0] * 48,
        aktuelle_stunde=7.25,
        modus="frueh",
        modus_netz="alle_platz",
    )
    assert plan[job["id"]]["start_h"] >= 7.25


def test_wunschzeit_wird_im_fruehmodus_bevorzugt():
    job = auftrag(
        "Staubsauger",
        "Max",
        1,
        dauer_h=1.0,
        wunschzeit_h=12.0,
    )
    plan, _, _ = plane(
        [job],
        [1000.0] * 48,
        aktuelle_stunde=8.0,
        modus="frueh",
        modus_netz="alle_platz",
    )
    assert plan[job["id"]]["start_h"] == pytest.approx(12.0)


def test_wunschzeit_die_bereits_vergangen_ist_ergibt_keinen_slot():
    job = auftrag(
        "Staubsauger",
        "Max",
        1,
        dauer_h=1.0,
        wunschzeit_h=12.0,
    )
    plan, ohne, _ = plane(
        [job],
        [1000.0] * 48,
        aktuelle_stunde=14.0,
        modus="frueh",
        modus_netz="alle_platz",
    )
    assert plan[job["id"]]["start_h"] is None
    assert ohne


def test_solar_modus_waehlt_einen_deutlich_besseren_morgen():
    job = auftrag("Staubsauger", "Max", 1, dauer_h=1.0)
    prognose = [200.0] * 24 + [0.0] * 10 + [1000.0] * 14

    plan, _, _ = plane(
        [job],
        prognose,
        aktuelle_stunde=8.0,
        modus="solar",
        modus_netz="alle_platz",
    )
    assert plan[job["id"]]["start_h"] >= 24.0


# ---------------------------------------------------------------------------
# Abhaengigkeiten und Planhorizont
# ---------------------------------------------------------------------------

def test_trockner_startet_nach_der_waschmaschine():
    waschmaschine = auftrag(
        "Waschmaschine", "Baumwolle Eco 40 °C (4 kg)", 1
    )
    trockner = auftrag(
        "Trockner", "Pflegeleicht schranktrocken 1200 U/min", 2
    )
    trockner["beziehung"] = ("nach", waschmaschine["id"])

    plan, _, _ = plane(
        [trockner, waschmaschine],
        [0.0] * 48,
        aktuelle_stunde=8.0,
        modus="frueh",
        modus_netz="alle_platz",
    )

    assert plan[waschmaschine["id"]]["start_h"] is not None
    assert (
    plan[trockner["id"]]["start_h"] + 1e-9
    >= plan[waschmaschine["id"]]["ende_h"]
)


def test_abhaengigkeitszyklus_wird_als_nicht_aufloesbar_markiert():
    a = auftrag("Staubsauger", "Max", 1, dauer_h=1.0)
    b = auftrag("PC", "Gaming", 2, dauer_h=1.0)
    a["beziehung"] = ("nach", b["id"])
    b["beziehung"] = ("nach", a["id"])

    plan, ohne, _ = plane(
        [a, b],
        [1000.0] * 48,
        aktuelle_stunde=8.0,
        modus="frueh",
        modus_netz="alle_platz",
    )

    assert plan[a["id"]]["start_h"] is None
    assert plan[b["id"]]["start_h"] is None
    assert len(ohne) == 2


@pytest.mark.xfail(
    strict=False,
    reason=(
        "Der aktuelle Planer ignoriert eine Abhaengigkeit, deren Auftrags-ID "
        "in der Auftragsliste fehlt."
    ),
)
def test_fehlender_vorgaenger_sollte_nicht_still_ignoriert_werden():
    job = auftrag("Staubsauger", "Max", 1, dauer_h=1.0)
    job["beziehung"] = ("nach", "nicht_vorhandener_auftrag")

    plan, ohne, _ = plane(
        [job],
        [1000.0] * 48,
        aktuelle_stunde=8.0,
        modus="frueh",
        modus_netz="alle_platz",
    )

    assert plan[job["id"]]["start_h"] is None
    assert ohne


def test_auftrag_passt_nicht_in_den_restlichen_prognosehorizont():
    job = auftrag("Waschmaschine", "Baumwolle Eco 60 °C (8 kg)", 1)
    plan, ohne, _ = plane(
        [job],
        [1000.0] * 2,
        aktuelle_stunde=0.0,
        modus="frueh",
        modus_netz="alle_platz",
    )
    assert plan[job["id"]]["start_h"] is None
    assert ohne


@pytest.mark.xfail(
    strict=False,
    reason=(
        "Der Planer validiert direkte Aufrufe mit Dauer 0 nicht. "
        "Die Streamlit-Oberflaeche verhindert diesen Eingabefall."
    ),
)
def test_dauer_null_sollte_abgewiesen_werden():
    job = auftrag("PC", "Gaming", 1, dauer_h=0.0)
    with pytest.raises(ValueError):
        plane(
            [job],
            [1000.0] * 48,
            aktuelle_stunde=8.0,
            modus="frueh",
            modus_netz="alle_platz",
        )


# ---------------------------------------------------------------------------
# Fenster, Restleistung und Energieerhaltung
# ---------------------------------------------------------------------------

def test_fenstersuche_liefert_passende_und_sortierte_fenster():
    fenster = finde_fenster(
        leistung_w=500.0,
        prognose_wh=[0.0, 500.0, 500.0, 0.0, 500.0],
        ab_stunde=0.0,
        min_solaranteil=0.8,
    )

    assert fenster[0] == pytest.approx((1.0, 3.0, 2.0))
    assert fenster[1] == pytest.approx((4.0, 5.0, 1.0))


def test_leere_auftragsliste_veraendert_prognose_nicht():
    prognose = [0.0, 200.0, 500.0]
    plan, ohne, rest = plane(
        [],
        prognose,
        aktuelle_stunde=0.0,
        modus="frueh",
        modus_netz="alle_platz",
    )
    assert plan == {}
    assert ohne == []
    assert rest.stundenwerte() == pytest.approx(prognose)


def test_geplante_solarenergie_ueberschreitet_nicht_gesamtprognose():
    rng = random.Random(42)
    prognose = [float(rng.randint(0, 1800)) for _ in range(48)]
    jobs = [
        auftrag("Staubsauger", "Max", n, dauer_h=rng.choice([0.5, 1.0, 1.5]))
        for n in range(1, 9)
    ]

    plan, _, rest = plane(
        jobs,
        prognose,
        aktuelle_stunde=0.0,
        modus="solar",
        modus_netz="alle_platz",
    )

    solar_summe = sum(e["solar_wh"] for e in plan.values())
    assert solar_summe <= sum(prognose) + 1e-6
    assert all(wert >= -1e-9 for wert in rest)


def test_ergebnisenergie_ist_nicht_negativ_und_summiert_sich():
    job = auftrag("Geschirrspüler", "Spar", 1)
    plan, _, _ = plane(
        [job],
        [2000.0] * 48,
        aktuelle_stunde=8.0,
        modus="frueh",
        modus_netz="alle_platz",
    )
    ergebnis = plan[job["id"]]

    assert ergebnis["solar_wh"] >= 0.0
    assert ergebnis["netz_wh"] >= 0.0
    assert ergebnis["solar_wh"] + ergebnis["netz_wh"] == pytest.approx(
        ergebnis["gesamt_wh"]
    )


def test_exklusive_geraete_werden_im_plan_zeitlich_getrennt():
    jobs = [
        auftrag("PC", "Gaming", 1, dauer_h=1.0),
        auftrag("Staubsauger", "Max", 2, dauer_h=0.5),
        auftrag("Kochherd", KLEIN, 3, dauer_h=1.0),
    ]

    plan, _, _ = plane(
        jobs,
        [3000.0] * 48,
        aktuelle_stunde=8.0,
        modus="frueh",
        modus_netz="alle_platz",
    )

    intervalle = [
        (aid, e["geraet"], e["programm"], e["start_h"], e["ende_h"])
        for aid, e in plan.items()
        if e["start_h"] is not None
    ]

    for i, (id1, g1, p1, s1, e1) in enumerate(intervalle):
        for id2, g2, p2, s2, e2 in intervalle[i + 1:]:
            assert not (s1 < e2 and s2 < e1), (
                f"{g1} ({p1}, {s1}-{e1}) überschneidet sich mit "
                f"{g2} ({p2}, {s2}-{e2})")
