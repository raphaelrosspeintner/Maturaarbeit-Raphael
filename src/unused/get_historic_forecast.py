import openmeteo_requests

import pandas as pd
import requests_cache
from retry_requests import retry

# Setup the Open-Meteo API client with cache and retry on error
cache_session = requests_cache.CachedSession('.cache', expire_after = 3600)
retry_session = retry(cache_session, retries = 5, backoff_factor = 0.2)
openmeteo = openmeteo_requests.Client(session = retry_session)

# Make sure all required weather variables are listed here
# The order of variables in hourly or daily is important to assign them correctly below
url = "https://historical-forecast-api.open-meteo.com/v1/forecast?latitude=47.14&longitude=8.440001&start_date=2025-06-01&end_date=2026-10-17&hourly=temperature_2m,wind_speed_10m,cloud_cover_high,cloud_cover_mid,cloud_cover_low,cloud_cover,precipitation,global_tilted_irradiance_instant,direct_radiation_instant,diffuse_radiation_instant&timezone=Europe%2FBerlin&tilt=37&azimuth=61"
params = {
	"latitude": 47.14,
	"longitude": 8.440001,
	"start_date": "2025-06-01",
	"end_date": "2026-10-17",
	"hourly": [
        "temperature_2m", "wind_speed_10m", "cloud_cover_high", "cloud_cover_mid", 
        "cloud_cover_low", "cloud_cover", "precipitation",
        "global_tilted_irradiance_instant", "direct_radiation_instant", "diffuse_radiation_instant"],
	"timezone": "Europe/Berlin",
	"tilt": 37,
	"azimuth": 61,
}
responses = openmeteo.weather_api(url, params = params)

# Process first location. Add a for-loop for multiple locations or weather models
response = responses[0]
print(f"Coordinates: {response.Latitude()}°N {response.Longitude()}°E")
print(f"Elevation: {response.Elevation()} m asl")
print(f"Timezone: {response.Timezone()}{response.TimezoneAbbreviation()}")
print(f"Timezone difference to GMT+0: {response.UtcOffsetSeconds()}s")

# Process hourly data. The order of variables needs to be the same as requested.
hourly = response.Hourly()
hourly_temperature_2m = hourly.Variables(0).ValuesAsNumpy()
hourly_wind_speed_10m = hourly.Variables(1).ValuesAsNumpy()
hourly_cloud_cover_high = hourly.Variables(2).ValuesAsNumpy()
hourly_cloud_cover_mid = hourly.Variables(3).ValuesAsNumpy()
hourly_cloud_cover_low = hourly.Variables(4).ValuesAsNumpy()
hourly_cloud_cover = hourly.Variables(5).ValuesAsNumpy()
hourly_precipitation = hourly.Variables(6).ValuesAsNumpy()
hourly_global_tilted_irradiance_instant = hourly.Variables(7).ValuesAsNumpy()
hourly_direct_radiation_instant = hourly.Variables(8).ValuesAsNumpy()
hourly_diffuse_radiation_instant = hourly.Variables(9).ValuesAsNumpy()

hourly_data = {
	"date": pd.date_range(
		start = pd.to_datetime(hourly.Time(), unit = "s", utc = True),
		end =  pd.to_datetime(hourly.TimeEnd(), unit = "s", utc = True),
		freq = pd.Timedelta(seconds = hourly.Interval()),
		inclusive = "left"
	).tz_convert(response.Timezone().decode())
}

hourly_data["temperature_2m"] = hourly_temperature_2m
hourly_data["wind_speed_10m"] = hourly_wind_speed_10m
hourly_data["cloud_cover_high"] = hourly_cloud_cover_high
hourly_data["cloud_cover_mid"] = hourly_cloud_cover_mid
hourly_data["cloud_cover_low"] = hourly_cloud_cover_low
hourly_data["cloud_cover"] = hourly_cloud_cover
hourly_data["precipitation"] = hourly_precipitation
hourly_data["global_tilted_irradiance_instant"] = hourly_global_tilted_irradiance_instant
hourly_data["direct_radiation_instant"] = hourly_direct_radiation_instant
hourly_data["diffuse_radiation_instant"] = hourly_diffuse_radiation_instant

hourly_dataframe = pd.DataFrame(data = hourly_data)
print("\nHourly data\n", hourly_dataframe)

hourly_dataframe.to_csv("Wetter Daten/prognose_historisch.csv", index=False)
print("Gespeichert:", len(hourly_dataframe), "Zeilen")