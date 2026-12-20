# Fog Watch: QA report

Scope: the browser UI, the API behaviour the UI depends on, the forecast and checker states, responsive layout, accessibility basics, and regression tests. Run against the local app (`tools/local_server.py`) and a scenario server (`tools/qa_scenarios.py`) with real Open-Meteo forecasts.

**Not tested here:** AWS. Nothing was deployed, no AWS settings were changed, and SNS email was not sent. AWS behaviour is covered only by the in-memory tests.

Environment: Windows 11, Microsoft Edge (Chromium) through the built-in browser pane and headless Edge for screenshots, Python unittest, SAM CLI. The admin key used was the local development placeholder (`local-dev-admin-key-change-me`), never the real key.

## 1. Results at a glance

| Area | Result |
|---|---|
| Automated tests (`python -m unittest discover -s tests`) | **69 run, 69 pass** (was 62 before this round; +5 duplicate/key tests, +2 image route tests) |
| `sam validate --template-file template.yaml --lint` | Pass |
| `sam build --no-use-container` | Pass |
| Browser UI interactions | Pass after fixes (see section 3 and the bug list) |
| Responsive audit at 9 viewports | No horizontal overflow at any size. Touch-target and copy fixes applied (section 4) |
| Keyboard focus and tab order | Pass (visible focus ring on inputs and buttons) |
| Admin key exposure | Pass: not in served HTML, API responses, server logs, or console |
| Console errors on a clean load | None |
| Failed network requests on a clean load | None (only from a server I stopped on purpose) |

## 2. Test inventory

Automated (`tests/`): 69 tests, all pass.
- Fog logic and API validation: 34 (`test_fog.py`)
- Checker lifecycle, outbox, locks, failure paths: 16 (`test_checker.py`)
- Product: forecast age, logs, stale flag, public redaction (3), duplicate and admin key (5), image route and path traversal (2), plus earlier tests (`test_product.py`)

Browser and live-data checks (run by hand through the browser pane and API calls):

| # | Check | Result |
|---|---|---|
| B1 | Submit with every field empty | Pass: "Give this place a name." plus latitude and longitude messages, each next to its field |
| B2 | Name only, lat and lon missing | Pass: lat and lon messages; name kept |
| B3 | Latitude 95, longitude 200, limit 50 | Pass: three field-level messages |
| B4 | Limit empty | Pass: "Enter an alert limit in metres." (fixed, see bug 6) |
| B5 | Limit 30000 | Pass: "Use a limit between 100 and 20,000 metres." |
| B6 | Valid add with the local key | Pass: "Added. Its first forecast check runs within 15 minutes." |
| B7 | Duplicate place (same coordinates) | Pass after fix: "This place is already on your list." (409) |
| B8 | Add several places | Pass: three places listed in order |
| B9 | Submit without an admin key (fresh page, key empty) | Pass after fix: key panel opens and the key field takes focus |
| B10 | Wrong admin key | Pass: "The admin key is wrong. Check it and try again." (401) |
| B11 | Correct local key | Pass: place added |
| B12 | Remove, then Cancel in the confirm dialog | Pass: place stays. The pane answers confirm dialogs with Cancel, so this ran for real |
| B13 | Remove, then OK | Pass, with a caveat: the pane can't click OK, so `window.confirm` was replaced with a stub that returns true. The stub recorded the expected question and the place was removed |
| B14 | Reload list | Pass: list reloads from the API. Renamed from "Refresh" (bug 5) |
| B15 | Failed reload (server stopped) | Pass: banner "Could not reach the server…" appears and the last good places stay visible |
| B16 | "Try again" after the server returns | Pass: banner clears |
| B17 | Fog risk state (Delhi, 6 km limit, real forecast 4.7 km) | Pass: "Fog risk" pill, red edge, red bars below the limit, limit line |
| B18 | Clear state (Jaipur, real forecast 7.3 km) | Pass: "Clear" pill, green bars |
| B19 | No-data state (upstream returns null values, real checker path) | Pass after fix: "No forecast data" and "No usable forecast for this place" (see bug 4) |
| B20 | Stale forecast (checkedAt three hours old) | Pass after fix: "Out of date" pill and amber warning (bug 3) |
| B21 | Empty state (no places) | Pass: photo panel, "No places yet", one call to action |
| B22 | Loading state | Not captured. The skeleton is shown only before the first load, which is faster than a screenshot. Covered by code reading only |
| B23 | Admin key kept out of HTML, API, logs, console | Pass (section 5) |
| B24 | Image route serves only allow-listed files; traversal returns 404 | Pass (`../template.yaml`, `index.html`, encoded traversal) |
| B25 | Public list hides coordinates and internal fields | Pass (API tests and live check) |

## 3. Bugs found, reproduced, fixed, and re-tested

1. **Duplicate places were accepted.** Adding the same coordinates twice created two entries.
   - Fix: `_create_watch` returns 409 "This place is already on your list." when coordinates match to 4 decimal places (about 11 m).
   - Tests: `DuplicateAndKeyTests` (5). Re-tested in the browser (B7).
2. **Missing admin key gave no pointer.** The message said "below the form" while the key panel was collapsed.
   - Fix: the message is "Enter the owner admin key to add or remove places.", and the panel opens and focuses the key field.
   - Re-tested: B9 (focus on `admin-key`, panel open).
3. **A stale forecast showed a green "Clear" pill.** An old result looked current.
   - Fix: stale places show a neutral "Out of date" pill and no risk or clear colouring. The amber warning stays.
   - Re-tested: B20.
4. **No-data cards showed time labels under an empty chart.** Times like "10:30 PM" appeared with no data.
   - Fix: the time axis is hidden when there are no points.
   - Re-tested: B19 (no axis, "No visibility data for this place yet").
5. **"Refresh" was misleading.** It only re-read saved results. Forecasts are fetched every 15 minutes by the scheduled checker, and there is no public way to force a fetch. Calling it "Refresh" implied a live fetch.
   - Fix: renamed to "Reload list" with a tooltip, and the subtitle says forecasts are checked every 15 minutes.
   - Not added: a manual forecast fetch. A public endpoint that calls Open-Meteo on every click would be easy to abuse, and an admin-only trigger would need a new AWS permission. Left for a later decision.
6. **Empty latitude or longitude said "must be between -180 and 180".** Empty fields were treated as invalid numbers.
   - Fix: empty fields say what is missing ("Enter a latitude, or use your current location.").
   - Re-tested: B1, B4.
7. **The hero preview was blank when the first load failed.**
   - Fix: "Forecasts unavailable" with a plain explanation. It shows no fake status.
   - Re-tested: error-state screenshot (08).
8. **Touch targets under 44 px.** The buttons were fixed to 44 px, the logo link, the "Owner admin key" summary, and the Open-Meteo footer link were 16 to 28 px tall. All fixed. Footer link now has 10 px vertical padding.
9. **Stats strip did not line up with the content.** It used a `display: contents` workaround and spanned the full width.
   - Fix: a real grid inside the same 1180 px wrapper as the page content.
10. **Place facts were cramped on phones.** Three columns at 360 px wrapped badly.
    - Fix: two columns on phones, with the forecast row full width.
11. **Screen readers would be spammed every 60 seconds.** The list, stats and preview were `aria-live`, so every refresh was announced.
    - Fix: removed from those three regions. Status messages (`role=status`) and the banner (`role=alert`) keep their live roles.
12. **Placeholder text contrast was about 3.8:1.** Raised to about 5.5:1.
13. **The error banner was too faint.** Its tint and border were stepped up for a clear error state.

Bugs confirmed as real and not fixed (see section 7): duplicate check race, no manual forecast fetch.

## 4. Responsive results

Audit method: in the browser pane at each size, check that the document is not wider than the viewport, that no text is clipped, and that interactive elements are at least 44 px tall. The pane reports a slightly smaller width when a vertical scrollbar is present (about 15 px at wider sizes). That is the scrollbar, not overflow.

| Viewport | Horizontal overflow | Clipped text | Targets under 44 px (before fix) | After fix |
|---|---|---|---|---|
| 360 × 800 | None | None | Logo, admin summary, footer link | Fixed |
| 375 × 812 | None | None | Same | Fixed |
| 390 × 844 | None | None | Same | Fixed |
| 430 × 932 | None | None | Same | Fixed |
| 768 × 1024 | None | None | Same | Fixed |
| 1024 × 768 | None | None | Same | Fixed |
| 1280 × 800 | None | None | Same | Fixed |
| 1440 × 900 | None | None | Same | Fixed |
| 1920 × 1080 | None | None | Same | Fixed |

Visual review at each size was done with the pane and with headless Edge screenshots. Fixes from that review: the facts row on phones (bug 10), the gauge value no longer overlaps the arc (earlier round), and the stats alignment (bug 9).

Limitation: headless Chromium has a minimum window width of about 500 px, so headless "mobile" screenshots are laid out at 500 px, not 390 px. They are labelled `mobile_500`. The 390 px behaviour rests on the pane audit above.

## 5. Accessibility and security checks

- **Keyboard:** tab order goes logo → nav → hero buttons → form → admin key → places. Focus ring visible on inputs and buttons (checked in the pane).
- **Labels and errors:** every input has a visible label. Field errors use `aria-describedby` and `role=alert`. The key panel is a native `details` element.
- **Semantics:** one `h1` (hero), `h2` for sections, `h3` for places. The gauge is `role=img` with an aria label stating the lowest visibility and the limit. The timeline is `role=img` with a title.
- **Images:** hero and empty-state photos are decorative (`alt=""`). Photo credits are in `ASSETS.md`.
- **Reduced motion:** a `prefers-reduced-motion` rule turns off animations and transitions. I could not force that preference in this environment, so this is verified by reading the CSS only.
- **Contrast:** main text and muted text are above 4.5:1 on the surface colour by calculation. Placeholder raised to about 5.5:1 (bug 12).
- **Admin key exposure:** checked with a search for the dev key in the served HTML (`/`), `GET /api/watches`, `POST /api/watches` response, the `401` response, the server stdout and stderr logs, the browser console, and `src/`. The key appears in none of them. It appears only in `tools/local_server.py` (the documented placeholder) and in tests.
- **Stored key:** the admin key is kept in `sessionStorage` for the tab, as designed. Any script running on the same origin could read it. The page has no third-party scripts. Noted as a known trade-off.
- **Console and network:** a clean load gives no console errors and no failed requests. The only errors came from a server I stopped on purpose.
- **Performance:** hero image 149 KB (1400 × 900), empty-state image 165 KB (1600 × 1067), no web fonts, no JavaScript libraries. The empty-state image is lazy-loaded.

## 6. Journey walk-through (first-time user)

1. **Open the page.** The hero says what the product does: checks the hourly forecast every 15 minutes, emails when fog risk starts or clears, and says it is a forecast, not a sensor reading. Clear.
2. **Empty state.** A photo panel, "No places yet", and "Add your first place". Clear.
3. **Add a place.** The form has per-field validation. A key is needed to save. The no-key message now opens the key panel (bug 2).
4. **See the place.** The card shows "Not checked yet" until the first 15-minute check, then the gauge, the timeline, and the status.
5. **Understand the forecast.** The gauge shows lowest visibility in the next six hours with a tick at the alert limit. The timeline colours each hour against the limit. Times show the device's time zone with the zone name. Reasonably clear. The gauge has no unit explanation beyond "lowest, next 6 h".
6. **Trigger a refresh.** Renamed to "Reload list" (bug 5). Forecasts update only every 15 minutes.
7. **Understand fog risk.** "Fog risk" pill, red edge, and red bars below the limit. The hero preview names the most urgent place. Clear.
8. **Remove a place.** The confirm dialog names the place and what happens. Cancel keeps it. Accept removes it.
9. **Reload the page.** The list reloads from the server. I reloaded several times during testing, but I did not run a separate check that starts from an empty list after a removal.

Confusing steps identified and fixed: bugs 2, 5, 6, and 7.

## 7. Remaining limitations (not fixed)

- **Duplicate check is not atomic.** It scans, then writes. Two simultaneous adds of the same place could both succeed. Acceptable for a personal tool; a conditional write on a coordinate key would fix it.
- **No manual forecast fetch.** Intentional (bug 5).
- **Watch-count cap is not atomic.** Known from earlier rounds.
- **No retry or backoff on Open-Meteo.** Known from earlier rounds.
- **Loading skeleton not captured** (B22).
- **Confirm OK path tested with a stub** (B13). The pane cannot click native dialogs.
- **Browser coverage:** Chromium (Edge) only. Firefox and Safari were not tested.
- **Real devices:** no physical phone was tested. Touch behaviour is from the emulated pane.
- **Reduced motion and animation smoothness:** not measured visually.
- **Mobile screenshots:** taken at the 500 px headless minimum (section 4).
- **Photographer names:** not recorded in `ASSETS.md` (licence checked on each page; names not confirmed).
- **Stored admin key:** kept in `sessionStorage` (section 5).
- **AWS:** not deployed. Nothing about AWS integration is verified. The SNS path is covered only by in-memory fakes.
- **Demo video:** not re-recorded, and not published, as requested. It shows the pre-redesign interface.

## 8. Screenshots

Folder `qa/screenshots/`. Desktop captures are 1440 px wide. Mobile captures are 500 px (headless minimum).

| File | What it shows |
|---|---|
| `01_desktop_1440_top.png` | Hero with the most urgent place |
| `02_desktop_1440_places_clear_and_no_data.png` | Full places page: clear, no-data and stale cards |
| `03_desktop_1440_empty_state.png` | Empty state |
| `04_desktop_1440_fog_risk.png` | Hero with fog risk, stats, add form, and the places list |
| `05_mobile_500_top.png` | Mobile hero |
| `06_mobile_500_places.png` | Mobile place cards (no-data, stale, clear) |
| `07_mobile_500_empty_state.png` | Mobile empty state |
| `08_desktop_1440_error_state.png` | Server unreachable: banner and "Forecasts unavailable" |

## 9. Commands run

```powershell
python -m unittest discover -s tests        # 69 tests, OK
sam validate --template-file template.yaml --region ap-south-1 --lint   # valid
sam build --template-file template.yaml --no-use-container               # Build Succeeded
python tools/local_server.py --port 8080    # live Open-Meteo, in-memory table
python tools/qa_scenarios.py --port 8081    # no-data and stale scenarios
python tools/local_server.py --port 8082    # empty state
```

## 10. Files changed in this round

- `src/api.py`: duplicate check (409); image route already present from the earlier round
- `src/static/index.html`: copy, validation messages, stale badge, no-data axis, key-panel reveal, touch targets, live-region cleanup, preview error state, placeholder contrast, banner contrast, stats alignment, phone facts layout
- `tests/test_product.py`: 5 duplicate and key tests, 2 image route tests (already present)
- `tools/qa_scenarios.py`: new, scenario server for no-data and stale states
- `qa/screenshots/`: 8 screenshots
- `QA_REPORT.md`: this report
- Docs: test count updated to 69 where it appeared
