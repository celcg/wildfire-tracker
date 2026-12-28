"""Canadian Fire Weather Index and the EFFIS danger level that follows from it.

Equations and their numbers: Van Wagner and Pickett (1985), Equations and FORTRAN
program for the Canadian Forest Fire Weather Index System, Forestry Technical
Report 33. Inputs are noon temperature (°C), relative humidity (%), wind (km/h)
and rain over the previous 24 hours (mm).
"""

from collections.abc import Iterable
from dataclasses import dataclass
from datetime import date
from math import exp, isfinite, log, sqrt


# Day-length factors by month, from tables 1 and 2. They apply to Galicia's latitude.
DMC_DAY_LENGTH = (6.5, 7.5, 9.0, 12.8, 13.9, 13.9, 12.4, 10.9, 9.4, 8.0, 7.0, 6.0)
DC_DAY_LENGTH = (-1.6, -1.6, -1.6, 0.9, 3.8, 5.8, 6.4, 5.0, 2.4, 0.4, -1.6, -1.6)

# Lower bound of each EFFIS class. A value on a bound belongs to the higher class.
LEVELS = (
    ("very_low", 0.0),
    ("low", 5.2),
    ("moderate", 11.2),
    ("high", 21.3),
    ("very_high", 38.0),
    ("extreme", 50.0),
)


@dataclass(frozen=True)
class Moisture:
    """Dryness carried from one day to the next. The defaults are the standard start."""

    ffmc: float = 85.0
    dmc: float = 6.0
    dc: float = 15.0


@dataclass(frozen=True)
class FireWeather:
    moisture: Moisture
    isi: float
    bui: float
    fwi: float


def _litter_moisture(ffmc: float) -> float:
    return 147.2 * (101 - ffmc) / (59.5 + ffmc)  # Eq. 1


def fine_fuel_moisture_code(
    previous: float, temperature: float, humidity: float, wind: float, rain: float,
) -> float:
    moisture = _litter_moisture(previous)
    if rain > 0.5:
        net = rain - 0.5  # Eq. 2
        wetted = moisture + 42.5 * net * exp(-100 / (251 - moisture)) * (1 - exp(-6.93 / net))
        if moisture > 150:
            wetted += 0.0015 * (moisture - 150) ** 2 * sqrt(net)  # Eq. 3b
        moisture = min(wetted, 250.0)

    warmth = 0.18 * (21.1 - temperature) * (1 - exp(-0.115 * humidity))
    near_saturation = exp((humidity - 100) / 10)
    drying_limit = 0.942 * humidity**0.679 + 11 * near_saturation + warmth  # Eq. 4
    wetting_limit = 0.618 * humidity**0.753 + 10 * near_saturation + warmth  # Eq. 5

    def rate(fraction: float) -> float:  # Eqs. 6 and 7
        return 0.581 * exp(0.0365 * temperature) * (
            0.424 * (1 - fraction**1.7) + 0.0694 * sqrt(wind) * (1 - fraction**8)
        )

    if moisture > drying_limit:
        moisture = drying_limit + (moisture - drying_limit) * 10 ** -rate(humidity / 100)
    elif moisture < wetting_limit:
        moisture = wetting_limit - (wetting_limit - moisture) * 10 ** -rate(1 - humidity / 100)
    return min(max(59.5 * (250 - moisture) / (147.2 + moisture), 0.0), 101.0)  # Eq. 10


def duff_moisture_code(
    previous: float, temperature: float, humidity: float, rain: float, month: int,
) -> float:
    code = previous
    if rain > 1.5:
        net = 0.92 * rain - 1.27  # Eq. 11
        moisture = 20 + 280 * exp(-0.023 * previous)
        if previous <= 33:
            slope = 100 / (0.5 + 0.3 * previous)  # Eq. 13a
        elif previous <= 65:
            slope = 14 - 1.3 * log(previous)  # Eq. 13b
        else:
            slope = 6.2 * log(previous) - 17.2  # Eq. 13c
        wetted = moisture + 1000 * net / (48.77 + slope * net)  # Eq. 14
        code = max(43.43 * (5.6348 - log(wetted - 20)), 0.0)  # Eq. 15
    drying = 1.894e-4 * (max(temperature, -1.1) + 1.1) * (100 - humidity)
    return code + drying * DMC_DAY_LENGTH[month - 1]  # Eqs. 16 and 17


def drought_code(previous: float, temperature: float, rain: float, month: int) -> float:
    code = previous
    if rain > 2.8:
        net = 0.83 * rain - 1.27  # Eq. 18
        stored = 800 * exp(-previous / 400)  # Eq. 19
        code = max(previous - 400 * log(1 + 3.937 * net / stored), 0.0)  # Eqs. 20 and 21
    evaporation = 0.36 * (max(temperature, -2.8) + 2.8) + DC_DAY_LENGTH[month - 1]
    return code + max(evaporation, 0.0) / 2  # Eqs. 22 and 23


def initial_spread_index(ffmc: float, wind: float) -> float:
    moisture = _litter_moisture(ffmc)
    dryness = 91.9 * exp(-0.1386 * moisture) * (1 + moisture**5.31 / 4.93e7)  # Eq. 25
    return 0.208 * exp(0.05039 * wind) * dryness  # Eqs. 24 and 26


def buildup_index(dmc: float, dc: float) -> float:
    if dmc == 0:
        return 0.0
    if dmc <= 0.4 * dc:
        return 0.8 * dmc * dc / (dmc + 0.4 * dc)  # Eq. 27a
    share = 1 - 0.8 * dc / (dmc + 0.4 * dc)
    return max(dmc - share * (0.92 + (0.0114 * dmc) ** 1.7), 0.0)  # Eq. 27b


def fire_weather_index(isi: float, bui: float) -> float:
    if bui <= 80:
        fuel = 0.626 * bui**0.809 + 2  # Eq. 28a
    else:
        fuel = 1000 / (25 + 108.64 * exp(-0.023 * bui))  # Eq. 28b
    intensity = 0.1 * isi * fuel  # Eq. 29
    if intensity <= 1:
        return intensity  # Eq. 30b
    return exp(2.72 * (0.434 * log(intensity)) ** 0.647)  # Eq. 30a


def next_day(
    previous: Moisture, *, month: int,
    temperature: float, humidity: float, wind: float, rain: float,
) -> FireWeather:
    if not all(map(isfinite, (temperature, humidity, wind, rain))):
        raise ValueError("Fire weather needs finite values")
    if not 0 <= humidity <= 100 or wind < 0 or rain < 0:
        raise ValueError("Humidity, wind or rain out of range")
    moisture = Moisture(
        fine_fuel_moisture_code(previous.ffmc, temperature, humidity, wind, rain),
        duff_moisture_code(previous.dmc, temperature, humidity, rain, month),
        drought_code(previous.dc, temperature, rain, month),
    )
    isi = initial_spread_index(moisture.ffmc, wind)
    bui = buildup_index(moisture.dmc, moisture.dc)
    return FireWeather(moisture, isi, bui, fire_weather_index(isi, bui))


def run_series(rows: Iterable, start: Moisture = Moisture()) -> list[tuple[date, FireWeather]]:
    """Carry dryness through consecutive NoonWeather rows of one cell."""
    results: list[tuple[date, FireWeather]] = []
    moisture = start
    for row in rows:
        if results and (row.day - results[-1][0]).days != 1:
            raise ValueError("Fire weather needs consecutive days")
        weather = next_day(
            moisture, month=row.day.month, temperature=row.temperature_c,
            humidity=row.humidity_pct, wind=row.wind_kmh, rain=row.rain_24h_mm,
        )
        results.append((row.day, weather))
        moisture = weather.moisture
    return results


def danger_level(fwi: float) -> str:
    if not isfinite(fwi) or fwi < 0:
        raise ValueError("Invalid Fire Weather Index")
    return next(name for name, bound in reversed(LEVELS) if fwi >= bound)
