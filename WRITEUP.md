# Fog Watch: visibility forecasts and alerts for places you leave from

## Problem

Winter fog can cut visibility in the early morning, and a person who drives or rides from a fixed place often only finds out when they are already outside. Weather apps mostly show a city-level forecast, not visibility for a specific place, and they do not tell you when conditions change.

## Our solution

Fog Watch lets you save the places you leave from, set the visibility limit you can accept for each one, and see the next six forecast hours as a timeline. Every 15 minutes a scheduled AWS Lambda fetches the hourly visibility forecast for each place from Open-Meteo, stores the result in DynamoDB, and sends an email through Amazon SNS only when forecast fog risk starts or clears.

Fog Watch is a visibility monitor. It does not track transport, routes or departure times.

## Why it matters

- **Per place, not per city.** Each saved place is checked at its own coordinates. The forecast model's grid cell sets the real resolution, which is coarser than a street.
- **Your limit.** Each place has its own threshold.
- **Honest about missing data.** If the forecast has no visibility values, the card says there is no forecast data and keeps its last known state. It never shows "clear" for missing data.
- **Honest about age.** Every card says it is a forecast and when it was last checked. A forecast older than 45 minutes is flagged as possibly out of date.
- **Quiet by design.** You get an email when the state changes, not on every check.

## Key features

1. Save a named place with coordinates, or use the browser's location.
2. A six-hour visibility timeline for each place, with bars coloured against your limit.
3. Status: fog risk, clear, no forecast data, or waiting for the first check.
4. Email alerts only on state change. Alerts are kept until the email service accepts them.
5. Admin key required to add or remove places. Anyone can see place names and forecasts. Coordinates are shown only to the admin.

## Technical architecture

- **Frontend:** one HTML page served by the API. No separate hosting.
- **API:** Amazon API Gateway (HTTP API) to a Python 3.13 Lambda.
- **Checker:** a second Python 3.13 Lambda, triggered by an EventBridge schedule every 15 minutes.
- **Data:** a DynamoDB table with the watch points, their state, the forecast timeline and a short-lived lock.
- **Alerts:** an SNS topic with an email subscription.
- **Forecast data:** [Open-Meteo](https://open-meteo.com/) hourly visibility, free and key-less.
- **Infrastructure:** one AWS SAM template (`template.yaml`).

The core logic (validation, status and timeline calculation, forecast age, the admin check, the checker workflow) is plain Python. The checker and the API take their AWS clients as parameters or use a table object, so the tests run without AWS.

## AWS integration

| Service | Role in Fog Watch |
|---|---|
| API Gateway (HTTP API) | Public entry point for the page and API |
| Lambda | Runs the API handler and the forecast checker |
| DynamoDB | Stores watch points, last state, timeline and lock |
| EventBridge | Runs the checker every 15 minutes |
| SNS | Sends alert emails on state change |
| CloudWatch Logs | Structured JSON log lines, 7-day retention |
| AWS SAM CLI | Validates and builds the template and the functions |

## What is verified, and how

| Claim | How it was checked | Result |
|---|---|---|
| Validation, fog logic, API authorization | `python -m unittest discover -s tests` | Pass (part of 69 tests) |
| Alert lifecycle, SNS and DynamoDB failures, retries | Checker tests against in-memory table and SNS fakes | Pass |
| Concurrent checker runs do not double-send; stale or deleted places are handled | Checker tests with overlapping runs and injected lock expiry | Pass (in-memory; not tested on real DynamoDB) |
| Public list hides coordinates and internal fields | API tests | Pass |
| Stale-forecast flag and structured logs | Unit tests | Pass |
| SAM template is valid | `sam validate --template-file template.yaml` | Valid |
| Functions package | `sam build --no-use-container` | Build succeeded |
| Real forecast data is fetched and processed | Local runner against live Open-Meteo data | Works (earlier run: Delhi flagged at a 6 km limit; the run after the latest changes shows Clear for a test place) |
| The page works in a browser | Browser pane against the local runner, plus earlier headless screenshots | Add, check, refresh and redacted list work; desktop and phone layouts rendered earlier |

**Not verified in the cloud.** The stack is not deployed. There is no live URL, no tested API Gateway, no DynamoDB behaviour under AWS, and no SNS email. The AWS account is blocked by organisation-level restrictions (see [DEPLOYMENT.md](DEPLOYMENT.md)). The tests use in-memory stand-ins, so AWS-specific behaviour such as conditional-write semantics is the least certain part.

## Innovation and differentiation

- **Timeline against the user's own limit,** rather than a single "fog: yes or no".
- **Missing data is not clear.** Many forecast tools default to "fine" when data is missing. Fog Watch does not.
- **Alert on change only,** with an alert outbox so a failed email is retried rather than lost.

## Security and privacy

- Reads are public and writes need an admin key. The key is compared in constant time, is never stored in the repository, and writes fail closed if the key is unset.
- The public list omits coordinates and internal fields.
- Place names are public to anyone who loads the page. Use a general label such as "Home".
- One shared admin key is single-owner access control. It is not multi-user authentication.

## Limitations

- Forecast, not observation. Fog can form between forecast hours.
- No transport or route data.
- Not deployed to AWS. The local runner uses an in-memory table and prints alerts.
- The 20-place cap is checked with a scan, so two simultaneous requests at the limit could both pass it.
- Alerts are at-least-once. A duplicate email is possible if SNS accepts a message and the follow-up write fails.
- Mobile layout checked in browser emulation only.

## Challenges and how we handled them

- **Forecast coverage.** Open-Meteo's visibility depends on the model, so some requests return no values. We added a `no_data` state, which never alerts and never reports clear, and tests for it.
- **AWS account access.** The account is blocked by organisation-level restrictions, so the cloud stack is not live. We ran the same handler code locally and say so plainly.
- **Alerts could be lost.** A failed email would silently disappear in the first version. We now store each alert before sending and retry it on later runs.
- **Overlapping runs.** Two scheduled runs could both send the same alert. Each place is now claimed with a conditional lock.
- **Authentication scope.** Cognito sign-in was out of reach in the time available, so we used an admin key for writes.

## Future scope

- Cognito sign-in, with per-user places and alert addresses.
- An observed-visibility source, so the app can show observed conditions as well as forecasts.
- Route-aware advice based on the user's usual departure time.
- Evaluation against observed fog, to measure forecast accuracy for Indian locations.

## AI disclosure

This project was built with Claude (Anthropic) through Claude Code. The assistant helped with research, architecture, code, tests, the frontend, the local demo tooling, the demo video narration and slides, and these documents. The team reviewed the work, ran the tests and checks shown here, and is responsible for the submission.
