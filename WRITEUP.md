# Fog Watch: visibility alerts for winter commutes

## Problem

Winter fog can cut visibility in the early morning and turn a normal commute into a missed train. Weather apps mostly show the city forecast, not the visibility at the specific place a person leaves from, and nothing tells them when it changes.

## Our solution

Fog Watch lets you save the places you travel from, set the visibility limit you can accept for each one, and see the next six hours as a timeline. Every 15 minutes, a scheduled AWS Lambda fetches the hourly visibility forecast for each place, stores the timeline in DynamoDB, and sends an email through SNS only when fog risk starts or clears.

## Why it matters

- **Specific to where you leave from.** The forecast is checked at your location, not for a whole city.
- **Your limit, not ours.** Each place has its own threshold.
- **Honest about missing data.** If the forecast has no visibility values, the app shows "No forecast data" and does not show "clear".
- **Quiet by design.** You get an email when something changes, not every check.

## Key features

1. Save a named place with coordinates, or use the browser's location.
2. A six-hour visibility timeline for each place, with bars coloured against your limit.
3. Status badges: fog risk, clear, no forecast data, or waiting for the first check.
4. Email alerts only on state change.
5. Admin key required to add or remove places. Anyone can view the list.

## Technical architecture

- **Frontend:** one HTML page served by the API. No separate hosting.
- **API:** Amazon API Gateway (HTTP API) to a Python 3.13 Lambda.
- **Checker:** a second Python 3.13 Lambda, triggered by an EventBridge schedule every 15 minutes.
- **Data:** a DynamoDB table with the watch points, their state, and the forecast timeline.
- **Alerts:** an SNS topic with an email subscription.
- **Forecast data:** [Open-Meteo](https://open-meteo.com/) hourly visibility, free and key-less.
- **Infrastructure:** one AWS SAM template (`template.yaml`).

The core logic (validation, status and timeline calculation, the admin check) is plain Python with no AWS calls, so it can be tested without AWS.

## AWS integration

| Service | Role in Fog Watch |
|---|---|
| API Gateway (HTTP API) | Public entry point for the page and API |
| Lambda | Runs the API handler and the forecast checker |
| DynamoDB | Stores watch points, last state and timeline |
| EventBridge | Runs the checker every 15 minutes |
| SNS | Sends alert emails on state change |
| CloudWatch Logs | Function logs, 7-day retention |
| AWS SAM CLI | Validates and builds the template and the functions |

## What is verified, and how

| Claim | How it was checked | Result |
|---|---|---|
| Core logic, API rules, and alert workflow work | `python -m unittest discover -s tests` | 42 tests, all pass (34 unit, 8 checker-workflow) |
| SAM template is valid | `sam validate --template-file template.yaml` | "is a valid SAM Template" |
| Functions package correctly | `sam build --no-use-container` | "Build Succeeded" for ApiFunction and CheckerFunction (python3.13) |
| Real forecast data is fetched and processed | Local run of the same handlers, checking live Open-Meteo data | Delhi and Jaipur checks completed; Delhi was flagged when its limit was set to 6 km |
| The page works in a browser | Browser and headless Edge screenshots of the local app | Desktop and phone layouts render |

**Not verified in the cloud:** the stack is not deployed, so there is no live URL, no tested API Gateway, and no tested SNS email. Those services are designed into the template but are blocked in our AWS account (see the submission checklist).

## Innovation and differentiation

- **Timeline plus limit:** the app shows the forecast hours against the user's own threshold, rather than a single "fog: yes/no".
- **Missing data is not clear:** many forecast tools quietly default to "fine" when data is missing. Fog Watch doesn't.
- **Alert on change only.** Most alert systems repeat themselves.

## Security

Reads are public and writes need an admin key. The key is compared in constant time, is never stored in the repository, and writes fail closed if the key is unset. The server validates every input, and the watch list is capped at 20. This is a single-owner model with no sign-in yet.

## Challenges and how we handled them

- **Forecast coverage.** Open-Meteo's visibility depends on the model, so some requests return no values. We added the `no_data` state and tests for it.
- **AWS account activation.** Our AWS account is not yet subscribed to the services needed for deployment, so the cloud stack is not live. We ran the same code locally instead and say so plainly.
- **Alert noise.** The checker stores the last state per place and alerts only on change.
- **Authentication scope.** Cognito sign-in was out of reach in the time available, so we used an admin key for writes.

## Future scope

- Cognito sign-in, with per-user places and alert addresses.
- Live train and bus status, so alerts reflect real delays.
- Route-aware advice, such as "leave 25 minutes earlier for your 8:40 connection".
- Evaluation against observed fog, to measure forecast accuracy for Indian locations.

## AI disclosure

This project was built with Claude (Anthropic) through Claude Code. The assistant helped with research, architecture, code, tests, the frontend, the local demo tooling, the demo video narration and slides, and these documents. The team reviewed the work, ran the tests and checks shown here, and is responsible for the submission.
