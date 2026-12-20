# Location and search checks (browser)

These checks run in the browser against a local server (`python tools/local_server.py --port 8080`). They stub the Geolocation API and the reverse-geocoding request, because a real browser permission prompt can't be driven from a script. The real prompt was not tested. See `QA_REPORT.md`.

Paste each block into the browser's JavaScript console on `http://127.0.0.1:8080/`.

## Geolocation states

```js
const wait = (ms) => new Promise((r) => setTimeout(r, ms));
const setGeo = (geo) => Object.defineProperty(navigator, "geolocation", { configurable: true, value: geo });
const msg = () => document.getElementById("locate-msg").textContent;
const out = {};

setGeo({ getCurrentPosition: (s, e) => e({ code: 1, message: "denied" }) });
document.getElementById("locate-btn").click(); await wait(300); out.denied = msg();

setGeo({ getCurrentPosition: (s, e) => e({ code: 2, message: "no fix" }) });
document.getElementById("locate-btn").click(); await wait(300); out.unavailable = msg();

setGeo({ getCurrentPosition: (s, e) => e({ code: 3, message: "slow" }) });
document.getElementById("locate-btn").click(); await wait(300); out.timeout = msg();

setGeo(undefined);
document.getElementById("locate-btn").click(); await wait(300); out.unsupported = msg();
out.buttonEnabled = !document.getElementById("locate-btn").disabled;
out;
```

Expected: each message names the situation, the timeout offers "Try again", and the button is enabled again at the end.

## Fix received, name lookup fails

```js
const realFetch = window.fetch.bind(window);
window.fetch = (url, opts) => String(url).includes("nominatim") ? Promise.reject(new TypeError("blocked")) : realFetch(url, opts);
setGeo({ getCurrentPosition: (s) => s({ coords: { latitude: 19.0760, longitude: 72.8777, accuracy: 30 } }) });
document.getElementById("locate-btn").click(); await wait(2500);
window.fetch = realFetch;
// Expected: the place is "Current location" and the warning says it can be renamed.
```

## Search (OpenStreetMap Nominatim)

```js
const search = document.getElementById("place-search");
const run = async (q) => { search.value = q; search.dispatchEvent(new Event("input", { bubbles: true })); await wait(3000); return [...document.querySelectorAll("#search-results button")].map((b) => b.innerText.split("\n")[0]); };
await run("Banjara Hills");
const karmanghat = await run("Karmanghat");
document.querySelector("#search-results button").click(); await wait(300);
({ karmanghat, chosenLat: chosen.lat, chosenLon: chosen.lon });
// Expected: "Karmanghat, Hyderabad" is listed (no stale Banjara Hills results),
// and the coordinates are 17.341 and 78.533.
```

The page must be opened from `http://127.0.0.1:8080/`. A `file://` copy cannot reach the search service.

## Insecure page

Open `http://<laptop-ip>:8080/` from another device or from the browser pane, then click "Use my current location". Expected: the message says location needs https or localhost.
