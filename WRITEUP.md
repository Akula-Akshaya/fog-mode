# Fog Mode: Winter commute fog alerts on AWS

## Problem

Winter fog is a daily risk for commuters in north India. Visibility can drop quickly in the early morning, and a delayed train or a missed connection turns into a late office or a missed family plan. People check forecasts by hand, if at all, and most forecast apps show general weather, not the visibility at the specific place they leave from.

## Our solution

Fog Mode lets you save the places you travel from, such as home and the station, with a visibility threshold for each. Every 15 minutes, a scheduled AWS Lambda checks the hourly visibility forecast for each place over the next six hours. When visibility is likely to fall below your threshold, you get an email. When it recovers, you get a second email. You only hear from it when something changes.

## Why it matters

- **Actionable, not just informative.** The alert tells you the lowest visibility expected, when it's expected, and what to do: leave earlier or check your connection before you travel.
- **Built for the season.** It runs for the winter months, when this risk is highest.
- **Low cost to run.** It's serverless: nothing runs between checks, and the whole demo fits within AWS free-tier limits.

## Key features

1. Save a named watch point with coordinates and a threshold, or use the browser's location.
2. Automatic checks every 15 minutes, for every watch point.
3. Alerts only on state changes, so you don't get the same email repeatedly.
4. Live status badges on the page, with the lowest visibility expected in the next six hours.
5. Admin-protected changes: anyone can view, but only the admin can add or remove watch points.

## Technical architecture

- **Frontend:** a single HTML page served by the API itself. No separate hosting.
- **API:** Amazon API Gateway (HTTP API) to one Python 3.13 Lambda. It serves the page and the JSON endpoints.
- **Checker:** a second Python 3.13 Lambda, triggered by an Amazon EventBridge schedule every 15 minutes.
- **Data:** an Amazon DynamoDB table for watch points and their last risk state.
- **Alerts:** an Amazon SNS topic that emails subscribers.
- **External data:** Open-Meteo's visibility forecast, which is free and needs no API key.
- **Infrastructure as code:** one AWS SAM template, so the full stack can be deployed or removed with one command.

The core logic (validation, fog assessment, and the authorization check) lives in pure Python functions with no AWS calls. That keeps it unit-tested: 28 tests run without AWS access.

## AWS integration

| Service | What it does here |
|---|---|
| API Gateway (HTTP API) | Public entry point for the page and API |
| Lambda | Runs the API handler and the fog checker |
| DynamoDB | Stores watch points and their last known state |
| EventBridge | Schedules the 15-minute check |
| SNS | Delivers email alerts on state changes |
| CloudWatch Logs | Function logs, retained for 7 days |
| SAM and CloudFormation | Defines and deploys everything from `template.yaml` |

## Innovation and differentiation

- **Location-specific.** Visibility is checked at each saved place, not for a whole city.
- **Event-driven, not polling by the user.** The user doesn't open the app to check. Alerts come to them.
- **Change-based alerting.** Most alert systems repeat themselves. This one only sends a message when the state changes.

## Security

Reads are public, and writes need an admin key. The key is compared in constant time and never stored in the repository. Server-side validation covers all inputs, with a cap of 20 watch points. The API fails closed when the key is unset.

## Challenges and how we solved them

- **Choosing a real data source.** We used visibility from the Open-Meteo forecast, which is free and has no key. We didn't have a reliable public train-status feed for India, so alerts reflect forecast fog, not confirmed delays. We're clear about that limit.
- **Authentication with a time limit.** Full sign-in with Cognito was more than we could safely build in the hackathon window. We used a single admin key for writes instead. It's simple to reason about, and the limit is documented.
- **Alert spam.** A naive design emails on every check. We store the last state per watch point and alert only on transitions.
- **Deployment access.** We hit an account-level service subscription block during deployment. (Status at submission: see the submission checklist.)

## Future scope

- Cognito sign-in and per-user watch points, with each user's own alert address.
- Live train and bus status feeds, so alerts reflect real delays.
- Route-aware advice: "leave 25 minutes earlier to catch your 8:40 connection."
- Mobile push notifications through SNS or a PWA.

## AI assistance disclosure

This project was built with Claude (Anthropic) through Claude Code, an AI coding assistant. The assistant helped design the architecture, wrote the code and tests, and drafted these documents. The team reviewed the code, ran the tests, and is responsible for the submission.
