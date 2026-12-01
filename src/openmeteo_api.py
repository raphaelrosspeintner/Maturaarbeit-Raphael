import openmeteo_requests
import pandas as pd
import requests_cache
from retry_requests import retry


ZEITZONE = "Europe/Berlin"
URL = "https://api.open-meteo.com/v1/forecast"


def hole_wetterdaten(tage=3):
    cache_session = requests_cache.CachedSession('.cache', expire_after = 3600)
    retry_session = retry(cache_session, retries = 5, backoff_factor = 0.2)
    client= openmeteo_requests.Client(session = retry_session)

# Reihenfolge entspricht den Trainingsskripten:
# time, temp_2m, is_day, precipitation(mm), wind_speed_10m, cloud_cover_total,
# cloud_cover_low, cloud_cover_mid, cloud_cover_high, global_tilted_irradiance,
# diffuse_radiation, direct_radiation

    params = {
        "latitude": 47.14514783161517,
        "longitude": 8.42662111072889,
        "hourly": ["temperature_2m", "is_day", "precipitation",
                "wind_speed_10m", "cloud_cover",
                "cloud_cover_low", "cloud_cover_mid", "cloud_cover_high",
                "global_tilted_irradiance", "diffuse_radiation",
                "direct_radiation"],
        "timezone": ZEITZONE,
        "forecast_days": tage,
        "tilt": 37,
        "azimuth": 61,
    }
    response = client.weather_api(URL, params=params)[0]
    hourly = response.Hourly()
    zeiten = pd.date_range(
        start = pd.to_datetime(hourly.Time(), unit = "s", utc = True),
        end =  pd.to_datetime(hourly.TimeEnd(), unit = "s", utc = True),
        freq = pd.Timedelta(seconds = hourly.Interval()),
        inclusive = "left"
    ).tz_convert(ZEITZONE)
    spalten = [
        "temp_2m", "is_day", "precipitation(mm)", "wind_speed_10m",
        "cloud_cover_total", "cloud_cover_low", "cloud_cover_mid",
        "cloud_cover_high", "global_tilted_irradiance",
        "diffuse_radiation", "direct_radiation",
    ]
    daten = {"Uhrzeit": zeiten}
    daten.update({name: hourly.Variables(i).ValuesAsNumpy()
                  for i, name in enumerate(spalten)})
    df = pd.DataFrame(daten)

    df["Uhrzeit"] = df["Uhrzeit"].dt.tz_localize(None)
    return df