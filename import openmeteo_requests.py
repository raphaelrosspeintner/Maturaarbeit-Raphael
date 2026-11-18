import openmeteo_requests

import pandas as pd
import requests_cache
from retry_requests import retry

# Setup the Open-Meteo API client with cache and retry on error
cache_session = requests_cache.CachedSession('.cache', expire_after = 3600)
retry_session = retry(cache_session, retries = 5, backoff_factor = 0.2)
openmeteo = openmeteo_requests.Client(session = retry_session)

# Reihenfolge entspricht den Trainingsskripten:
# time, temp_2m, is_day, precipitation(mm), wind_speed_10m, cloud_cover_total,
# cloud_cover_low, cloud_cover_mid, cloud_cover_high, global_tilted_irradiance,
# diffuse_radiation, direct_radiation
url = "https://api.open-meteo.com/v1/forecast"
params = {
    "latitude": 47.14,
    "longitude": 8.440001,
    "hourly": ["temperature_2m", "is_day", "precipitation",
               "wind_speed_10m", "cloud_cover",
               "cloud_cover_low", "cloud_cover_mid", "cloud_cover_high",
               "global_tilted_irradiance", "diffuse_radiation",
               "direct_radiation"],
    "timezone": "Europe/Berlin",
    "forecast_days": 3,
    "tilt": 37,
    "azimuth": 61,
}
responses = openmeteo.weather_api(url, params = params)

response = responses[0]
print(f"Coordinates: {abs(response.Latitude())}°{'S' if response.Latitude() < 0 else 'N'} {abs(response.Longitude())}°{'W' if response.Longitude() < 0 else 'E'}")
print(f"Elevation: {response.Elevation()} m asl")
print(f"Timezone: {response.Timezone()}{response.TimezoneAbbreviation()}")
print(f"Timezone difference to GMT+0: {response.UtcOffsetSeconds()}s")

# Die Indizes müssen exakt der Reihenfolge in params["hourly"] entsprechen
hourly = response.Hourly()
hourly_temperature_2m = hourly.Variables(0).ValuesAsNumpy()
hourly_is_day = hourly.Variables(1).ValuesAsNumpy()
hourly_precipitation = hourly.Variables(2).ValuesAsNumpy()
hourly_wind_speed_10m = hourly.Variables(3).ValuesAsNumpy()
hourly_cloud_cover = hourly.Variables(4).ValuesAsNumpy()
hourly_cloud_cover_low = hourly.Variables(5).ValuesAsNumpy()
hourly_cloud_cover_mid = hourly.Variables(6).ValuesAsNumpy()
hourly_cloud_cover_high = hourly.Variables(7).ValuesAsNumpy()
hourly_global_tilted_irradiance = hourly.Variables(8).ValuesAsNumpy()
hourly_diffuse_radiation = hourly.Variables(9).ValuesAsNumpy()
hourly_direct_radiation = hourly.Variables(10).ValuesAsNumpy()

hourly_data = {
    "date": pd.date_range(
        start = pd.to_datetime(hourly.Time(), unit = "s", utc = True),
        end =  pd.to_datetime(hourly.TimeEnd(), unit = "s", utc = True),
        freq = pd.Timedelta(seconds = hourly.Interval()),
        inclusive = "left"
    ).tz_convert(response.Timezone().decode())
}

hourly_data["temperature_2m"] = hourly_temperature_2m
hourly_data["is_day"] = hourly_is_day
hourly_data["precipitation"] = hourly_precipitation
hourly_data["wind_speed_10m"] = hourly_wind_speed_10m
hourly_data["cloud_cover"] = hourly_cloud_cover
hourly_data["cloud_cover_low"] = hourly_cloud_cover_low
hourly_data["cloud_cover_mid"] = hourly_cloud_cover_mid
hourly_data["cloud_cover_high"] = hourly_cloud_cover_high
hourly_data["global_tilted_irradiance"] = hourly_global_tilted_irradiance
hourly_data["diffuse_radiation"] = hourly_diffuse_radiation
hourly_data["direct_radiation"] = hourly_direct_radiation

hourly_dataframe = pd.DataFrame(data = hourly_data)
hourly_dataframe = hourly_dataframe.rename(columns={
    "date": "Uhrzeit",
    "temperature_2m": "temp_2m",
    "cloud_cover": "cloud_cover_total",
    "precipitation": "precipitation(mm)",
})

# Zeitzone entfernen, damit es zum Training passt (lokale Uhrzeit bleibt erhalten)
hourly_dataframe["Uhrzeit"] = hourly_dataframe["Uhrzeit"].dt.tz_localize(None)

print("\nHourly data\n", hourly_dataframe)