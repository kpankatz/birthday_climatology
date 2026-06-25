#!/usr/bin/env python3
"""
tmax_tmin_tmean.py

Fetch hourly temperature data for a given lat/lon from meteostat and
compute tmax, tmin, tmean for a given calendar day (00:00-23:59 UTC).

Requires: pip install meteostat --break-system-packages

Usage (CLI):
    python3 tmax_tmin_tmean.py --lat 50.1109 --lon 8.6821 --date 2026-06-01

As a module:
    from tmax_tmin_tmean import get_daily_temps
    result = get_daily_temps(50.1109, 8.6821, "2026-06-01")
"""

import argparse
import datetime as dt
import sys

import meteostat


def get_daily_temps(lat: float, lon: float, date: str) -> dict:
    """
    Fetch hourly temperature data for the given point and compute
    tmax, tmin, tmean for the given calendar day (00:00-23:59 UTC).

    Parameters
    ----------
    lat, lon : float
        Coordinates of the station / nearest gridpoint.
    date : str
        Date in 'YYYY-MM-DD' format.

    Returns
    -------
    dict with keys: date, lat, lon, tmax, tmin, tmean, n_hours
    """
    day = dt.datetime.strptime(date, "%Y-%m-%d")
    start = day
    end = day + dt.timedelta(hours=23, minutes=59)

    point = meteostat.Point(lat, lon)
    ts = meteostat.hourly(point, start, end, timezone="UTC")
    df = ts.fetch()

    if df.empty or "temp" not in df.columns or df["temp"].dropna().empty:
        raise ValueError(f"No temperature data available for ({lat}, {lon}) on {date}")

    temp = df["temp"].dropna()

    return {
        "date": date,
        "lat": lat,
        "lon": lon,
        "tmax": round(float(temp.max()), 1),
        "tmin": round(float(temp.min()), 1),
        "tmean": round(float(temp.mean()), 1),
        "n_hours": int(temp.size),
    }


def main():
    parser = argparse.ArgumentParser(
        description="Compute tmax/tmin/tmean from meteostat hourly data for a given date and location."
    )
    parser.add_argument("--lat", type=float, required=True, help="Latitude")
    parser.add_argument("--lon", type=float, required=True, help="Longitude")
    parser.add_argument("--date", required=True, help="Date in YYYY-MM-DD (calendar day, 00-24 UTC)")
    args = parser.parse_args()

    try:
        result = get_daily_temps(args.lat, args.lon, args.date)
    except Exception as e:
        print(f"Error: {e}", file=sys.stderr)
        sys.exit(1)

    print(f"Date:  {result['date']}")
    print(f"Point: {result['lat']}, {result['lon']}")
    print(f"tmax:  {result['tmax']:.1f} °C")
    print(f"tmin:  {result['tmin']:.1f} °C")
    print(f"tmean: {result['tmean']:.1f} °C  (n={result['n_hours']} hourly values)")


if __name__ == "__main__":
    main()
