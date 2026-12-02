from planer import konflikte

KLEIN = "Kleines Feld (14,5 cm)"
MITTEL = "Mittleres Feld (18 cm)"
GROSS = "Grosses Feld (21 cm)"


def eintrag(geraet, programm, start=10, ende=12):
    return {
        "geraet": geraet,
        "programm": programm,
        "start_h": start,
        "ende_h": ende,
    }


def test_vier_kochfelder_duerfen_parallel_laufen():
    plan = {
        "klein_1": eintrag("Kochherd", KLEIN),
        "mittel_1": eintrag("Kochherd", MITTEL),
        "gross_1": eintrag("Kochherd", GROSS),
    }
    weiterer_kleiner_topf = {
        "geraet": "Kochherd",
        "programm": KLEIN,
        "dauer_h": 1,
    }

    # Zweites kleines Feld: insgesamt vier Felder gleichzeitig.
    assert not konflikte(weiterer_kleiner_topf, 10, plan)


def test_fuenfter_topf_hat_keinen_freien_platz():
    plan = {
        "klein_1": eintrag("Kochherd", KLEIN),
        "klein_2": eintrag("Kochherd", KLEIN),
        "mittel_1": eintrag("Kochherd", MITTEL),
        "gross_1": eintrag("Kochherd", GROSS),
    }
    weiterer_kleiner_topf = {
        "geraet": "Kochherd",
        "programm": KLEIN,
        "dauer_h": 1,
    }

    # Drittes kleines Feld wäre ein fünftes Feld und muss abgelehnt werden.
    assert konflikte(weiterer_kleiner_topf, 10, plan)


def test_pc_darf_nicht_gleichzeitig_mit_kochen_laufen():
    plan = {"herd": eintrag("Kochherd", KLEIN)}
    pc = {"geraet": "PC", "programm": "Gaming", "dauer_h": 1}

    assert konflikte(pc, 10, plan)


def test_geschirrspueler_darf_parallel_zum_kochen_laufen():
    plan = {"herd": eintrag("Kochherd", KLEIN)}
    geschirrspueler = {
        "geraet": "Geschirrspüler",
        "programm": "Spar",
        "dauer_h": 1,
    }

    assert not konflikte(geschirrspueler, 10, plan)