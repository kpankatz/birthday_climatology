 #!/usr/bin/env python3
"""
birthday_climatology.py

For a given calendar day (day.month, e.g. "17.04") and a lat/lon point, or
station id, fetch hourly temperature data for that day across every year 
available in meteostat's database, and compute the climatological 
tmax, tmin and tmean (i.e. the average of each year's daily tmax/tmin/tmean) and
absolute max and min values across all available years.

Requires: pip install meteostat --break-system-packages

Usage (CLI):
    python3 climatology_on_given_day.py --lat 50.1109 --lon 8.6821 --date 24.06.
    python3 climatology_on_given_day.py --lat 50.1109 --lon 8.6821 --date 24.06. --debug

As a module:
    from climatology_on_given_day import get_climatology
    result = get_climatology(31.5674, 10.3033, "17.04.")
"""

import argparse
import calendar
import datetime as dt
import logging
import sys

import meteostat


def enable_debug_logging() -> None:
    """Surface meteostat's internal logger so provider/station fetch failures are visible."""
    logger = logging.getLogger("meteostat")
    logger.setLevel(logging.DEBUG)
    handler = logging.StreamHandler(sys.stderr)
    handler.setFormatter(logging.Formatter("[meteostat] %(levelname)s: %(message)s"))
    logger.addHandler(handler)


def _nearest_station_id(point: meteostat.Point) -> str:
    """Return the ID of the real station closest to the given point."""
    nearby = meteostat.stations.nearby(point, limit=1)
    if nearby.empty:
        raise ValueError(f"No weather station found near ({point.latitude}, {point.longitude})")
    return str(nearby.index[0])


def _year_range(station_id: str) -> tuple[int, int]:
    """
    Auto-detect the first/last year with any data for this station.

    Note: meteostat's inventory covers all granularities (hourly, daily,
    monthly) combined, so the returned range may be wider than what is
    actually available at hourly resolution. Years without hourly data
    are simply skipped during the climatology loop below.
    """
    inv = meteostat.stations.inventory(station_id)
    if inv.start is None or inv.end is None:
        raise ValueError(f"No inventory data for station {station_id}")
    return inv.start.year, inv.end.year


def _daily_temps_for_year(station_id: str, year: int, day: int, month: int) -> dict | None:
    """
    Fetch temps for one specific day.month in one year and aggregate.
    Tries hourly data first (aggregated to tmax/tmin/tmean); if that
    returns nothing, falls back to meteostat's precomputed daily
    tmax/tmin/temp(mean) for the same day. Returns None if neither has data.

    Queries by real station ID, not a Point: meteostat's default
    file-based providers only serve real stations. Passing a Point
    creates a virtual "$0001" station that these providers can't find,
    resulting in spurious 404s for every request.
    """
    if month == 2 and day == 29 and not calendar.isleap(year):
        return None  # skip Feb 29 in non-leap years

    target_day = dt.date(year, month, day)

    # --- attempt 1: hourly data, aggregated ---
    start = dt.datetime(year, month, day)
    end = start + dt.timedelta(hours=23, minutes=59)

    ts = meteostat.hourly(station_id, start, end, timezone="UTC")
    df = ts.fetch()

    if df is not None and not df.empty and "temp" in df.columns:
        temp = df["temp"].dropna()
        if not temp.empty:
            return {
                "year": year,
                "tmax": float(temp.max()),
                "tmin": float(temp.min()),
                "tmean": float(temp.mean()),
                "n_hours": int(temp.size),
                "source": "hourly",
            }

    # --- attempt 2: precomputed daily data ---
    ts_daily = meteostat.daily(station_id, target_day, target_day)
    df_daily = ts_daily.fetch()

    if df_daily is None or df_daily.empty:
        return None

    row = df_daily.iloc[0]
    tmax = row.get("tmax")
    tmin = row.get("tmin")
    tavg = row.get("temp")  # meteostat's daily "mean" column is named 'temp', not 'tavg'

    # need at least tmax/tmin, or tavg as a last resort for all three
    if tmax is None or tmin is None or (tmax != tmax) or (tmin != tmin):  # NaN check
        if tavg is None or tavg != tavg:
            return None
        tmax = tmin = tavg

    if tavg is None or tavg != tavg:
        tavg = (tmax + tmin) / 2

    return {
        "year": year,
        "tmax": float(tmax),
        "tmin": float(tmin),
        "tmean": float(tavg),
        "n_hours": 0,
        "source": "daily",
    }


def get_climatology(
    date: str,
    lat: float | None = None,
    lon: float | None = None,
    station_id: str | None = None,
    start_year: int | None = None,
    end_year: int | None = None,
) -> dict:
    """
    Compute the climatological tmax/tmin/tmean for a given day.month
    across all years available for a station.

    Provide either (lat, lon) to look up the nearest station, or
    station_id directly to skip that lookup.

    Parameters
    ----------
    date : str
        Day and month in 'DD.MM' or 'DD.MM.' format, e.g. '24.06' or '24.06.'.
    lat, lon : float, optional
        Coordinates used to look up the nearest station. Ignored if station_id is given.
    station_id : str, optional
        A meteostat station ID to query directly, bypassing the lat/lon lookup.
    start_year, end_year : int, optional
        Restrict the year range instead of auto-detecting it from the
        station's inventory. Useful for quick tests (e.g. last 10 years)
        instead of sweeping the full historical record.

    Returns
    -------
    dict with keys: date, lat, lon, station_id, start_year, end_year,
    n_years, tmax, tmin, tmean, years
    (years -> list of per-year dicts that went into the average)
    """
    date = date.strip().rstrip(".")
    day_str, month_str = date.split(".")
    day, month = int(day_str), int(month_str)

    if station_id is None:
        if lat is None or lon is None:
            raise ValueError("Either station_id, or both lat and lon, must be provided")
        point = meteostat.Point(lat, lon)
        station_id = _nearest_station_id(point)

    if start_year is None or end_year is None:
        auto_start, auto_end = _year_range(station_id)
        if start_year is None:
            start_year = auto_start
        if end_year is None:
            end_year = auto_end

    # Exclude the current (in-progress) year: meteostat appears to splice in
    # near-real-time model/forecast data for the current year rather than
    # purely observed values, which would otherwise contaminate the
    # absolute max/min (and, to a lesser extent, the climatological mean).
    current_year = dt.date.today().year
    years_to_query = [y for y in range(start_year, end_year + 1) if y != current_year]

    yearly_results = []
    for year in years_to_query:
        result = _daily_temps_for_year(station_id, year, day, month)
        if result is not None:
            yearly_results.append(result)

    if not yearly_results:
        location_desc = f"({lat}, {lon})" if lat is not None else f"station {station_id}"
        raise ValueError(
            f"No hourly data found for {date} in any year ({start_year}-{end_year}) "
            f"near {location_desc}. Check network access "
            "or try --debug for details."
        )

    n = len(yearly_results)
    tmax = sum(r["tmax"] for r in yearly_results) / n
    tmin = sum(r["tmin"] for r in yearly_results) / n
    tmean = sum(r["tmean"] for r in yearly_results) / n
    n_hourly = sum(1 for r in yearly_results if r["source"] == "hourly")
    n_daily = n - n_hourly

    abs_max_record = max(yearly_results, key=lambda r: r["tmax"])
    abs_min_record = min(yearly_results, key=lambda r: r["tmin"])

    return {
        "date": date,
        "lat": lat,
        "lon": lon,
        "station_id": station_id,
        "start_year": start_year,
        "end_year": end_year,
        "n_years": n,
        "n_hourly": n_hourly,
        "n_daily": n_daily,
        "tmax": round(tmax, 1),
        "tmin": round(tmin, 1),
        "tmean": round(tmean, 1),
        "abs_max": round(abs_max_record["tmax"], 1),
        "abs_max_year": abs_max_record["year"],
        "abs_min": round(abs_min_record["tmin"], 1),
        "abs_min_year": abs_min_record["year"],
        "years": yearly_results,
    }


def main():
    parser = argparse.ArgumentParser(
        description=(
            "Compute climatological tmax/tmin/tmean for a given day.month "
            "across all years available from meteostat, for a given lat/lon."
        )
    )
    parser.add_argument("--lat", type=float, help="Latitude (used to find nearest station; ignored if --id is given)")
    parser.add_argument("--lon", type=float, help="Longitude (used to find nearest station; ignored if --id is given)")
    parser.add_argument("--id", dest="station_id", help="Meteostat station ID to query directly (skips lat/lon lookup)")
    parser.add_argument("--date", required=True, help="Day and month as DD.MM or DD.MM. (e.g. 24.06 or 24.06.)")
    parser.add_argument(
        "--start-year", type=int, default=None,
        help="Restrict the climatology to this start year instead of auto-detecting from the station inventory",
    )
    parser.add_argument(
        "--end-year", type=int, default=None,
        help="Restrict the climatology to this end year instead of auto-detecting from the station inventory",
    )
    parser.add_argument(
        "--debug",
        action="store_true",
        help="Show meteostat's internal log (which providers/stations were tried and why they failed)",
    )
    args = parser.parse_args()

    if not args.station_id and (args.lat is None or args.lon is None):
        parser.error("Provide either --id, or both --lat and --lon")

    if args.debug:
        enable_debug_logging()

    try:
        result = get_climatology(
            args.date,
            lat=args.lat,
            lon=args.lon,
            station_id=args.station_id,
            start_year=args.start_year,
            end_year=args.end_year,
        )
    except Exception as e:
        print(f"Error: {e}", file=sys.stderr)
        sys.exit(1)

    print(f"Date (day.month): {result['date']}")
    if result["lat"] is not None:
        print(f"Point:            {result['lat']}, {result['lon']}")
    print(f"Station:          {result['station_id']}")
    print(f"Years used:       {result['n_years']} (range queried: {result['start_year']}-{result['end_year']})")
    print(f"  from hourly:    {result['n_hourly']}")
    print(f"  from daily:     {result['n_daily']}")
    print(f"tmax:             {result['tmax']:.1f} °C")
    print(f"tmin:             {result['tmin']:.1f} °C")
    print(f"tmean:            {result['tmean']:.1f} °C")
    print(f"abs. max:         {result['abs_max']:.1f} °C  (in {result['abs_max_year']})")
    print(f"abs. min:         {result['abs_min']:.1f} °C  (in {result['abs_min_year']})")


if __name__ == "__main__":
    main()
