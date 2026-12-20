# Fog Watch: QA report (consumer redesign round)

Scope: the location permission fix, plain-language weather, alerts, the consumer redesign, backend changes, and regression tests. Tested on the local server (`tools/local_server.py`) with real Open-Meteo and OpenStreetMap / Open-Meteo geocoding responses where the browser pane could reach them. Nothing was deployed to AWS, and no video was published.

## 1. Summary

| Area | Result |
|---|---|
| Unit and checker tests (`python -m unittest discover -s tests`) | **78 run, 78 pass** (was 69) |
| `sam validate --template-file template.yaml --lint` | Pass |
| `sam build --no-use-container` | Pass |
| Location permission states (stubbed Geolocation API) | Pass: denied, unavailable, timeout (with retry), unsupported, insecure page |
| Location success and name lookup (real OpenStreetMap response) | Pass |
| Name lookup failure keeps coordinates | Pass |
| Place search (real Open-Meteo geocoding) | Pass |
| Save with and without owner key, advanced limit validation | Pass |
| Plain-language status, summary, and details (real and constructed data) | Pass |
| Risk states: dense, reduced, custom limit above 1 km | Pass after fixes (see section 3) |
| Responsive, 375 px pane audit | No overflow; no target under 44 px (footer links fixed) |
| Console errors on a clean load | None |
| Admin key in page, source, or API | Not found |
| Coordinates in the public list | Not returned |

## 2. Location: the root cause of "permission refused"

Original code (`src/static/index.html`, the `locate-btn` handler):

1. **Every failure was reported as a refusal.** The error callback always showed "Location permission was refused." Timeouts, unavailable positions, and insecure pages all got this text. That is the main bug. The browser's permission prompt can only be refused with error code 1.
2. **The prompt never appeared on a plain-http address.** Chrome and Edge do not offer geolocation on a non-local `http://` origin. Opening the app at `http://192.168.1.18:8080` from a phone is such a page. The old code either showed "can't share its location" or, with the stub in a browser that still exposes the API, reached the error callback.
3. **A 10-second timeout was short** for a first GPS fix, so slow devices reported a failure too quickly.
4. **A thrown error could freeze the button.** Nothing cleared the busy state if `getCurrentPosition` threw. The fix for this round found it in testing.

What changed:
- Each error code has its own message. Only code 1 says access is blocked, and it explains how to allow it in the browser's site settings.
- Code 3 (timeout) and code 2 (unavailable) offer "Try again".
- `window.isSecureContext` is checked first. On an insecure page, the message explains why and points to search.
- The Permissions API is used only for a development log. It is optional, and a missing or failing API never blocks the request.
- The lookup for the area's name is separate. If it fails, the valid coordinates are kept and the place is saved as "Current location" with a rename option.
- A thrown error releases the busy state.
- Development logs (`localhost` only) show codes and states, never coordinates.

What I could not test: the real prompt. The browser pane cannot click native permission dialogs, so the stubs drive the same code paths the browser would. Whether the real prompt appears depends on the browser's stored permission for the site, which I cannot see.

## 3. Bugs found and fixed in this round

1. **"Permission refused" for every error** (section 2).
2. **Locate button could stay disabled** if the Geolocation call threw. Fixed.
3. **A custom alert limit above 1 km was described as fog.** A place with a 20 km limit and a 4.7 km forecast showed "Reduced visibility possible", and its alert email said "Severity: reduced visibility". Fixed: the wording is "Below your alert limit", the email says the forecast is above the 1 km fog level, and the place does not count as fog in the summary or the "Fog possible" stat.
4. **Dense-fog wording covered milder hours.** The sentence described the whole window, including hours at 800 m or 900 m. Fixed: the dense sentence uses only hours under 400 m, and falls back to the alert window when there are none.
5. **Footer links were 41 px tall.** Fixed to 44 px.
6. **Stats and summary disagreed.** The "Fog possible" count included custom-limit places. Fixed with the same rule.

## 4. Browser checks (location)

Each check was run in the browser pane. The scripts are in `tests/browser/location_checks.md`.

| # | Check | Result |
|---|---|---|
| L1 | Permission denied (code 1) | Pass: "Location access is blocked for this site…" with instructions |
| L2 | Position unavailable (code 2) | Pass: "Your device couldn't work out where it is…", with Try again |
| L3 | Timeout (code 3) | Pass: "Finding your location took too long…", with Try again |
| L4 | Geolocation not available | Pass: "This browser can't share location…" and the button is enabled again |
| L5 | Position received, real name lookup | Pass: coordinates resolve to "Mumbai Zone 5, Mumbai"; the place is selectable and saveable |
| L6 | Position received, name lookup blocked | Pass: "We found you, but couldn't look up the area's name…"; saved as "Current location" |
| L7 | Search "Pune" (real geocoding) | Pass: six results with region and country; picking one fills the place and name |
| L8 | Change place | Pass: returns to search |
| L9 | Insecure page at `http://192.168.1.18:8080` | Pass: "Automatic location needs a secure page (https) or localhost…" |
| L10 | Save with no owner key | Pass: "Add the owner admin key…"; Owner access opens and takes focus |
| L11 | Save with the local key and a valid place | Pass: "Alerts are on for Pune, Maharashtra…"; the place appears in the list |
| L12 | Advanced limit of 50 m | Pass: "Use a limit between 100 and 20,000 metres." beside the field, and Advanced settings opens |

Not tested: a real phone on the LAN address. Chrome on Android does not offer location on plain http, so the phone will show message L9 until the page is served over https (see section 8).

## 5. Plain-language checks

| # | Check | Result |
|---|---|---|
| P1 | Clear for six hours, a reduced window later today or tomorrow | Pass: "Clear for the next six hours. Reduced visibility is possible between 5:30 AM and 8:30 AM tomorrow." |
| P2 | Clear for 24 hours | Pass: "No fog expected in the next 24 hours. You probably won't need to change your plans." |
| P3 | Dense fog, under 400 m | Pass: "Dense fog possible"; "Very poor visibility is forecast between 1:08 AM and 3:08 AM tomorrow…" |
| P4 | Reduced visibility, 400 m to 1 km | Pass: "Reduced visibility possible"; "Visibility may be reduced…" |
| P5 | Custom limit above 1 km (4.7 km against a 20 km limit) | Pass after fix 3 |
| P6 | Stale forecast (checked 3 h ago) | Pass: "Forecast out of date"; "Don't rely on this until it updates." |
| P7 | No usable forecast | Pass: "Forecast unavailable" |
| P8 | Waiting for first forecast | Pass: "Waiting for first forecast" |
| P9 | Summary when all places are clear | Pass: "Good evening! Fog is unlikely in Test place over the next 24 hours." |
| P10 | Summary with no places | Pass: "Good evening. Let's find your place." |
| P11 | Summary when the server cannot be reached | Pass: "Forecasts unavailable" |
| P12 | Time zone | Pass: times are shown in the viewer's zone, and the zone name appears in Weather details and the summary. Times on UTC hours fall on :30 in India, which is correct |

Alert text checks (unit tests): the window is "between 03:00 and 04:00 UTC"; the severity line reads "dense fog, under 400 m"; "Forecast updated … UTC" is included; "This is a forecast, not an observation" is included; the custom-limit case says it is above the 1 km fog level.

## 6. Alerts and duplicate prevention

- An alert is sent once when fog risk starts and once when it clears (`test_checker.py`, existing tests).
- A change from reduced to dense inside the same event sends no second email. The stored severity updates silently (new test).
- Alerts are sent as before (6-hour window, 1 km default, outbox and lock behaviour unchanged).
- Alert subjects changed: "Fog Watch: fog may affect travel near …" and "Fog Watch: fog alert cleared near …".

## 7. Data and privacy

- The forecast is stored for 24 hours (25 hourly values from the current hour, inclusive). The alert window is still 6 hours.
- The public list returns `severity`, which is new. It does not return coordinates (checked: no `latitude` or `longitude` keys).
- The admin key does not appear in the served page, in `src/`, or in any API response.
- Coordinates are sent to Open-Meteo (forecast and search) and to OpenStreetMap Nominatim (name lookup). The footer and the location step say so.

## 8. Limitations and open items

- **Phone location needs https.** Plain `http://192.168.1.18:8080` cannot use location. Options: serve over https (for example through AWS, which needs your approval, or a trusted local certificate on the phone), or search for the place by name on the phone.
- **Adding places still needs the owner key.** The backend is single-owner by design. Ordinary sign-up and per-user alert emails need a backend redesign and are not part of this round.
- **Alert emails go to the owner's SNS subscription.** The app cannot subscribe a new person to alerts.
- **Change location** means adding the new place and removing the old one, because the API has no edit endpoint.
- **Humidity, dew point and cloud cover** are not requested, so the page does not describe them. See `docs/WEATHER_METRICS.md`.
- **Model resolution** is not stated. The page says the forecast covers a wider area, not the street.
- **Alert times are UTC** because the checker does not know the place's time zone. The dashboard uses the viewer's zone.
- **Real permission prompt not tested** (section 2).
- **Reduced-motion and loading skeleton** were not captured visually.
- **Browser coverage:** Chromium only. No physical phone.

## 9. Screenshots

Folder `qa/screenshots/` (desktop captures are 1440 px wide; mobile captures use the 500 px headless minimum).

| File | Shows |
|---|---|
| `01_desktop_1440_top.png` | Welcome, plain-language summary, stats |
| `02_desktop_1440_places.png` | How it works, setup steps, three places with plain status |
| `03_desktop_1440_welcome_empty.png` | No places yet: welcome and steps |
| `04_desktop_1440_error_state.png` | Server unreachable: "Forecasts unavailable" and banner |
| `05_mobile_500_top.png` | Mobile welcome and summary |
| `06_mobile_500_places.png` | Mobile places and status |
| `07_mobile_500_welcome_empty.png` | Mobile welcome with no places |

Not captured: Weather details open, and the location message states. The pane screenshot showed Weather details working; the headless capture can't open a details element.

## 9a. Search update: neighbourhoods and exact coordinates

The first search used Open-Meteo's geocoding, which only lists cities and larger places. "Karmanghat" returned nothing.

Change: search now uses OpenStreetMap Nominatim (free, no key), which lists neighbourhoods, suburbs, roads and cities, each with exact coordinates.

Bug found while testing: results from the cache were appended to the previous list, so the first click could pick the wrong place. Fixed: the list is cleared first.

Checks (browser pane, real responses):
- "Karmanghat" → "Karmanghat, Hyderabad" (Area). Picked coordinates 17.341, 78.533, matching the service.
- "Koramangala" → Bengaluru area first, then roads and other places with the same name.
- "Banjara Hills" → Hyderabad and Coimbatore results, labelled by region.
- Save with the local key → "Alerts are on for Karmanghat, Hyderabad"; a forecast check stored 25 hourly values.

Limitation: the coordinates are exact, but the forecast is a model value for a wider area. Nearby points in one neighbourhood usually share a forecast.

Nominatim policy: at most one request a second. The page waits half a second after typing and caches results. Heavy public use would need a self-hosted or commercial geocoder.

## 10. Commands run

```powershell
python -m unittest discover -s tests      # 78 tests, OK
sam validate --template-file template.yaml --region ap-south-1 --lint   # valid
sam build --template-file template.yaml --no-use-container               # Build Succeeded
python tools/local_server.py --host 0.0.0.0 --port 8080                  # phone-facing local server
```
