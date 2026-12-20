# Weather metrics: source, meaning, and thresholds

Fog Watch uses one forecast variable. Everything else on the page is derived from it.

## The data

| Field | Source | What it means | What it does not mean |
|---|---|---|---|
| `hourly.visibility` (metres) | [Open-Meteo forecast API](https://open-meteo.com/en/docs), no key | The modelled horizontal visibility for each forecast hour, at the nearest model grid point to the place | Not a sensor reading. Not your street. Not current conditions |
| Forecast hours | same API, `timezone=UTC`, `forecast_days=2` | Hourly steps, stored as UTC strings | Local clock time. The browser converts them to the viewer's time zone |
| `checkedAt` | Fog Watch checker | When the checker last stored a forecast for the place | When the model last ran |

Place search and names use OpenStreetMap's Nominatim service (free, no key) through the browser. Search finds neighbourhoods, suburbs, roads and cities, and each result carries exact coordinates. Nominatim's usage policy allows about one request per second; the page waits half a second after typing and caches repeat queries.

Precision: the place's coordinates are exact, but the forecast value is a model value for the surrounding area. Two points a few hundred metres apart in the same neighbourhood usually get the same forecast. The exact coordinates let Fog Watch pick the right area; they do not make the forecast street-level.

Current observed conditions are not used anywhere. Open-Meteo's forecast endpoint is queried only for hourly visibility, and the page says that everything it shows is a forecast.

Grid resolution: the forecast describes a wide area around the point. The page says this in the "Source" line of Weather details. The exact grid size depends on which model Open-Meteo selects, and I did not verify it for this product, so the docs do not quote a number.

## Thresholds

| Band | Visibility | Basis |
|---|---|---|
| Dense fog (strong warning) | under 400 m | US National Weather Service: a Dense Fog Advisory is issued when visibility is expected to fall to a quarter mile (about 400 m) or less over a large area, usually for two hours or more ([NWS fog safety](https://www.weather.gov/wrn/fog-sm)) |
| Reduced visibility (advisory) | 400 m to under 1 km | Fog is conventionally visibility under 1 km, used in aviation and public forecasting. The 1 km figure comes from the [UNDRR glossary entry for fog](https://www.undrr.org/understanding-disaster-risk/terminology/hips/mh0202), which cites international agreement. The publicly quoted WMO figure was not checked against a WMO document |
| Clear | 1 km or more | Above the fog definition |

Default alert: visibility under 1 km within the next six hours. That is the default "Alert me when fog may affect travel" setting, and the place's alert limit is 1,000 m unless the owner changes it under Advanced settings.

Why two bands: a single number suggests that everything above it is safe and everything below it is dangerous. Neither is true. Under 400 m is the level at which the NWS issues a warning, so it is shown as "Very poor visibility". The 400 m to 1 km band is described as "may be reduced", and the page never says that travel is safe or unsafe at any value.

## Wording rules

- "Fog may affect travel" when the forecast is below the alert limit. "Fog will" is never used.
- Times come from the forecast hours. The page says "between 5:30 AM and 8:30 AM tomorrow", not "at exactly".
- The page says "forecast", "may", and "possible", and it never claims a commute or road condition.
- Stale data (checker last ran more than 45 minutes ago) is labelled "Forecast out of date" and gets no risk colour.

## Limitations

- Humidity, dew point and cloud cover are not requested, so the page does not describe them. Adding them would mean extending the fetch and the storage.
- Times are shown in the viewer's time zone. A place far from the viewer is shown in the wrong zone, so this works best for people at or near the place they are monitoring.
- Alert emails use UTC times, because the checker does not know the place's time zone.
