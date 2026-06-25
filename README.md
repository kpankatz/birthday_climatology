usage: birthday_climatology.py [-h] [--lat LAT] [--lon LON] [--id STATION_ID]
                               --date DATE [--start-year START_YEAR]
                               [--end-year END_YEAR] [--debug]

Compute climatological tmax/tmin/tmean for a given day.month across all years
available from meteostat, for a given lat/lon.

options:
  -h, --help            show this help message and exit
  --lat LAT             Latitude (used to find nearest station; ignored if
                        --id is given)
  --lon LON             Longitude (used to find nearest station; ignored if
                        --id is given)
  --id STATION_ID       Meteostat station ID to query directly (skips lat/lon
                        lookup)
  --date DATE           Day and month as DD.MM or DD.MM. (e.g. 24.06 or
                        24.06.)
  --start-year START_YEAR
                        Restrict the climatology to this start year instead of
                        auto-detecting from the station inventory
  --end-year END_YEAR   Restrict the climatology to this end year instead of
                        auto-detecting from the station inventory
  --debug               Show meteostat's internal log (which
                        providers/stations were tried and why they failed)
