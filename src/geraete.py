

#Gerätetypen: fix (Fixe Dauer und Verbrauch), variabel (Nutzer bestimmt Dauer, Leistung ist konstant), kurz (sehr kurze Vorgänge)

def h(stunden, minuten=0):
    return stunden + minuten / 60


GERAETE = {
    "Waschmaschine": {
        "typ": "fix",
        "programme": {
            "Baumwolle Eco 60 °C (8 kg)":  {"kwh": 0.90, "dauer_h": h(2, 59), "temp": 60, "kg": 8.0},
            "Baumwolle Eco 60 °C (4 kg)":  {"kwh": 0.88, "dauer_h": h(2, 59), "temp": 60, "kg": 4.0},
            "Baumwolle Eco 40 °C (4 kg)":  {"kwh": 0.53, "dauer_h": h(2, 59), "temp": 40, "kg": 4.0},

            "Baumwolle 90 °C (8 kg)":      {"kwh": 2.10, "dauer_h": h(2, 29), "temp": 90, "kg": 8.0},
            "Baumwolle 60 °C (8 kg)":      {"kwh": 1.35, "dauer_h": h(2, 29), "temp": 60, "kg": 8.0},
            "Baumwolle 60 °C (4 kg)":      {"kwh": 1.15, "dauer_h": h(2, 19), "temp": 60, "kg": 4.0},
            "Baumwolle 40 °C (8 kg)":      {"kwh": 0.92, "dauer_h": h(2, 39), "temp": 40, "kg": 8.0},
            "Baumwolle 40 °C (4 kg)":      {"kwh": 0.65, "dauer_h": h(2, 29), "temp": 40, "kg": 4.0},
            "Baumwolle 20 °C (8 kg)":      {"kwh": 0.35, "dauer_h": h(2, 39), "temp": 20, "kg": 8.0},

            "Pflegeleicht 30 °C (3,5 kg)": {"kwh": 0.45, "dauer_h": h(1, 59), "temp": 30, "kg": 3.5},

            "Feinwäsche 30 °C (2 kg)":     {"kwh": 0.25, "dauer_h": h(1, 9),  "temp": 30, "kg": 2.0},

            "Wolle 30 °C (2 kg)":          {"kwh": 0.23, "dauer_h": h(0, 39), "temp": 30, "kg": 2.0},

            "Express 20 40 °C (3,5 kg)":   {"kwh": 0.34, "dauer_h": h(0, 20), "temp": 40, "kg": 3.5},

            "Oberhemden 60 °C (2 kg)":     {"kwh": 0.77, "dauer_h": h(1, 31), "temp": 60, "kg": 2.0},

            "ECO 40-60 (8 kg)":            {"kwh": 0.77, "dauer_h": h(3, 39), "temp": 42, "kg": 8.0},
            "ECO 40-60 (4 kg)":            {"kwh": 0.40, "dauer_h": h(2, 39), "temp": 31, "kg": 4.0},
            "ECO 40-60 (2 kg)":            {"kwh": 0.20, "dauer_h": h(2, 39), "temp": 25, "kg": 2.0},
        },
    },

    "Trockner": {
        "typ": "fix",
        "programme": {
            "Baumwolle schranktrocken 800 U/min":   {"kwh": 3.95, "dauer_h": h(2, 4), "kg": 6.0},
            "Baumwolle schranktrocken 1000 U/min":  {"kwh": 3.45, "dauer_h": h(1, 49), "kg": 6.0},
            "Baumwolle schranktrocken 1200 U/min":  {"kwh": 3.10, "dauer_h": h(1, 40), "kg": 6.0},
            "Baumwolle schranktrocken 1400 U/min":  {"kwh": 2.95, "dauer_h": h(1, 35),  "kg": 6.0},
            "Baumwolle schranktrocken 1600 U/min":  {"kwh": 2.85, "dauer_h": h(1, 32),  "kg": 6.0},
            "Baumwolle schranktrocken 1800 U/min":  {"kwh": 2.60, "dauer_h": h(1, 24),  "kg": 6.0},

            "Baumwolle bügelfeucht 800 U/min":      {"kwh": 3.25, "dauer_h": h(1, 38),  "kg": 6.0},
            "Baumwolle bügelfeucht 1000 U/min":     {"kwh": 2.80, "dauer_h": h(1, 27),  "kg": 6.0},
            "Baumwolle bügelfeucht 1200 U/min":     {"kwh": 2.50, "dauer_h": h(1, 17),  "kg": 6.0},
            "Baumwolle bügelfeucht 1400 U/min":     {"kwh": 2.30, "dauer_h": h(1, 13),  "kg": 6.0},
            "Baumwolle bügelfeucht 1600 U/min":     {"kwh": 2.20, "dauer_h": h(1, 10),  "kg": 6.0},
            "Baumwolle bügelfeucht 1800 U/min":     {"kwh": 1.90, "dauer_h": h(1, 2),  "kg": 6.0},

            "Pflegeleicht schranktrocken 1000 U/min": {"kwh": 1.55, "dauer_h": h(0, 53), "kg": 3.0},
            "Pflegeleicht schranktrocken 1200 U/min": {"kwh": 1.25, "dauer_h": h(0, 44), "kg": 3.0},
            "Pflegeleicht bügelfeucht 1200 U/min":    {"kwh": 1.05, "dauer_h": h(0, 39), "kg": 3.0},

            "Synthetic schranktrocken 800 U/min":   {"kwh": 1.40, "dauer_h": h(1, 37),  "kg": 2.0},

            "Automatic schranktrocken 800 U/min":   {"kwh": 2.10, "dauer_h": h(1, 36),  "kg": 3.5},

            "Oberhemden schranktrocken 600 U/min":  {"kwh": 1.25, "dauer_h": h(0, 54),  "kg": 2.0},

            "Jeans schranktrocken 900 U/min":       {"kwh": 2.00, "dauer_h": h(1, 39),  "kg": 3.0},

            "Finish Wolle 1000 U/min":              {"kwh": 0.15, "dauer_h": h(0, 4),   "kg": 2.0},

            "Glätten 1000 U/min":                   {"kwh": 0.25, "dauer_h": h(0, 8),   "kg": 3.0},
        },
    },

    "Geschirrspüler": {
        "typ": "fix",
        "programme": {
            "Spar":               {"kwh": 1.05, "dauer_h": h(2, 45)},
            "Normal 50 °C":       {"kwh": 1.20, "dauer_h": h(1, 0)},
            "Universal 55 °C":    {"kwh": 1.20, "dauer_h": h(1, 22)},
            "Universal Plus 55 °C": {"kwh": 1.25, "dauer_h": h(1, 50)},
            "Intensiv 75 °C":     {"kwh": 1.70, "dauer_h": h(2, 15)},
            "Vorspülen":          {"kwh": 0.06, "dauer_h": h(0, 11)},
        },
    },

    "Backofen": {
        "typ": "variabel",
        "programme": {
            "Ober-/Unterhitze": {"leistung_w": 1100},
            "Umluft":           {"leistung_w": 710},
        },
    },

    "Kochherd": {
        "typ": "variabel",
        "programme": {
            "Kleines Feld (14,5 cm)": {"leistung_w": 1200, "kapazitaet": 2},
            "Mittleres Feld (18 cm)":   {"leistung_w": 1800, "kapazitaet": 1},
            "Grosses Feld (21 cm)":     {"leistung_w": 2200, "kapazitaet": 1},
        },
    },

    "Staubsauger": {
        "typ": "variabel",
        "programme": {
            "Soft": {"leistung_w": 50},
            "Med":  {"leistung_w": 300},
            "Max":  {"leistung_w": 480},
        },
    },

    "PC": {
        "typ": "variabel",
        "programme": {
            "Alltag": {"leistung_w": 200},
            "Gaming": {"leistung_w": 440},
        },
    },

    "Kaffeemaschine": {
        "typ": "kurz",
        "programme": {
            "Espresso": {"leistung_w": 350, "dauer_h": 20 / 3600},   # ca. 20s
            "Lungo":    {"leistung_w": 350, "dauer_h": 38 / 3600},   # ca. 38s
        },
    },
}

STANDARD_KAPAZITAET = 1

KONFLIKT_GRUPPEN = [{"Staubsauger", "Kochherd", "PC"},]
IGNORIERE_UEBERLAPPUNG = {"Kaffeemaschine"}
PARALELE_PROGRAMME = {"Kochherd"}

