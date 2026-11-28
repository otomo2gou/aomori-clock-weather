"""Generate the RealityClock forecast for the public Aomori City station."""
import argparse
from datetime import date, datetime, timedelta, timezone
import json
import math
from pathlib import Path
from urllib.parse import urlencode

from common import read_url, write_json

JST = timezone(timedelta(hours=9))
ENDPOINT = "https://api.open-meteo.com/v1/forecast"
STATION = ("aomori", "青森県（青森市）", 40.82167, 140.76833)
DAILY = ("sunrise", "sunset", "temperature_2m_max", "temperature_2m_min",
         "precipitation_probability_max")
CURRENT = ("temperature_2m", "weather_code", "is_day")


def number(value, lower, upper, integer=False):
    if value is None:
        return None
    if type(value) not in (int, float) or not math.isfinite(value) or not lower <= value <= upper:
        raise ValueError("Invalid numeric measurement")
    if integer and value != int(value):
        raise ValueError("Expected an integer")
    return int(value) if integer else value


def local_time(value):
    stamp = datetime.fromisoformat(value)
    if stamp.tzinfo is not None:
        raise ValueError("Expected a local timestamp")
    return stamp.replace(tzinfo=JST)


def solar_time(value, day):
    if value is None:
        return None
    stamp = local_time(value)
    if stamp.date() != day:
        raise ValueError("Solar event belongs to another day")
    return stamp.strftime("%H:%M")


def convert_region(raw, region, now):
    code, name, lat, lon = region
    if raw["utc_offset_seconds"] != 32400 or raw["timezone"] not in ("Asia/Tokyo", "Japan"):
        raise ValueError(f"Wrong timezone: {code}")
    # Grid coordinates may differ slightly from the requested station.
    if abs(raw["latitude"] - lat) > 0.5 or abs(raw["longitude"] - lon) > 0.5:
        raise ValueError(f"Unexpected forecast grid: {code}")
    current, daily = raw["current"], raw["daily"]
    observed = local_time(current["time"])
    if observed > now + timedelta(minutes=5) or observed < now - timedelta(hours=3):
        raise ValueError(f"Unexpected model timestamp: {code}")
    dates = [date.fromisoformat(s) for s in daily["time"]]
    today = now.astimezone(JST).date()
    if dates != [today + timedelta(days=i) for i in (-1, 0, 1)]:
        raise ValueError(f"Missing expected forecast dates: {code}")
    if any(len(daily[k]) != len(dates) for k in DAILY):
        raise ValueError(f"Invalid forecast array: {code}")
    rows = []
    for index, day in enumerate(dates):
        rise, sunset = (solar_time(daily[k][index], day) for k in DAILY[:2])
        high = number(daily["temperature_2m_max"][index], -100, 80)
        low = number(daily["temperature_2m_min"][index], -100, 80)
        rain = number(daily["precipitation_probability_max"][index], 0, 100)
        if (rise is not None and sunset is not None and rise >= sunset) or (
                high is not None and low is not None and high < low):
            raise ValueError(f"Invalid daily extrema or sun times: {code}, {day}")
        rows.append({"date": day.isoformat(), "sunrise": rise, "sunset": sunset,
                     "maxC": high, "minC": low, "rainProbabilityMax": rain})
    is_day = number(current["is_day"], 0, 1, integer=True)
    return {"id": code, "name": name, "observedAtJst": observed.isoformat(),
            "temperatureC": number(current["temperature_2m"], -100, 80),
            "weatherCode": number(current["weather_code"], 0, 999, integer=True),
            "isDay": None if is_day is None else bool(is_day), "daily": rows}


def generate(fetch=read_url, now=None):
    now = now or datetime.now(timezone.utc)
    query = urlencode({"latitude": STATION[2], "longitude": STATION[3],
                       "current": ",".join(CURRENT), "daily": ",".join(DAILY),
                       "timezone": "Asia/Tokyo", "past_days": 1, "forecast_days": 2})
    raw = json.loads(fetch(ENDPOINT + "?" + query))
    record = convert_region(raw, STATION, now)
    return {"schemaVersion": 1, "source": "Open-Meteo", "timezone": "Asia/Tokyo",
            "generatedAtUtc": now.isoformat(timespec="seconds").replace("+00:00", "Z"),
            "regions": [record]}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", required=True, type=Path)
    args = parser.parse_args()
    write_json(args.output, generate())
