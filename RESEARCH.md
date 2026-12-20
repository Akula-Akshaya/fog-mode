# Competitive research and positioning

Scope: a short, time-boxed review done on 20 December 2026 during the hackathon.
It covers what I checked, what I found, and the decision it led to. I did not
inspect the source code of the projects below, and I did not test any commercial
app. The notes come from public search results and project pages.

## Projects and products reviewed

| Project | What it does | Strength | Gap for our use case |
|---|---|---|---|
| [FogOrNot](https://github.com/webmasterraj/FogOrNot) (open source) | Hourly fog predictions for San Francisco neighbourhoods | Focused on fog only | Single city; no per-location alerts; no alerting |
| [OpenSky](https://github.com/es1228/OpenSky) (open source) | Weather app with hourly and daily forecasts, built with React and TypeScript | Clean general forecast UI | No visibility alerts, no travel features |
| DriveSafe: Fog & Snow (commercial iOS app) | Fog and snow alerts for drivers | Shows the driving-risk use case | Closed source; road-focused |
| Climavision, Meteomatics (commercial APIs) | Visibility forecasts and route-based queries for logistics | Production-grade data and coverage | Enterprise pricing; not built for a single commuter |
| Tomorrow.io, Met Office rail services | Weather-to-rail impact data | Strong rail domain expertise | Not open source; aimed at operators |

Sources: [Open-Meteo docs](https://open-meteo.com/en/docs), the project links above, and public product pages found by search.

## Data source check: Open-Meteo visibility

- Visibility is an instantaneous value in metres, with a maximum of about 24 km.
- Its availability depends on the forecast model. Some models do not provide visibility at all, so a request can return no values.
- **Consequence for the app:** a missing forecast must never be reported as "clear". Fog Watch now has a separate `no_data` status, and it does not send alerts for that state.

## Decision

- **Keep the concept**, which is location-specific visibility alerts for winter commutes. The research shows no open-source project doing per-location fog alerting.
- **Reposition** around one clear question: "Will visibility at the place I leave from drop below my limit in the next six hours?"
- **One differentiating feature:** a six-hour visibility timeline for each place, with bars coloured against the user's own limit, and an honest "no data" state.
- **Not built:** train-status integration. We found no reliable public source for it in the time available, and we don't want to fake it.

## What the research does not prove

- We did not measure how well Open-Meteo visibility matches real fog for Indian locations. Forecasts can be wrong, and the app says so.
- We did not survey user needs. The positioning is our judgement.
