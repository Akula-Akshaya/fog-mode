# Fog Watch

**Winter commute fog alerts, built on AWS.**
Save the places you travel from. Fog Watch checks the visibility forecast every 15 minutes and emails you when fog is likely to drop it below your threshold, so you can leave early or check your connection before you set out.

Built for the AWS Winter Hacks (WeMakeDevs x AWS Builder Center), theme: *Build for winter, run it on AWS.*

## Features

- **Watch points:** name a place, give its coordinates, and set an alert threshold (default 1000 m).
- **Six-hour timeline:** each place shows its next six forecast hours as bars, coloured against your own limit.
- **Honest about missing data:** if the forecast has no visibility values, the place shows "No forecast data". It is never reported as "clear".
- **Scheduled checks:** an EventBridge rule runs a Lambda every 15 minutes.
- **Real data:** hourly visibility forecasts from [Open-Meteo](https://open-meteo.com/) (free, no key). Fog risk is flagged when visibility drops below your threshold in the next 6 hours.
- **Alerts on change only:** one email when fog risk starts and one when it clears. No repeat spam.
- **Single-page app:** served by the same API, with a responsive layout and a "use my location" button. (Not yet tested on physical phones.)
- **Admin-protected writes:** anyone can view the list. Adding or removing a watch point requires the admin key.

## Architecture

```mermaid
flowchart LR
    U[Browser] -->|GET / and /api/watches| APIGW[API Gateway HTTP API]
    U -->|POST / DELETE + X-Admin-Key| APIGW
    APIGW --> APIL[Lambda: fog-mode-api]
    APIL <--> DDB[(DynamoDB: fog-mode-watches)]
    EB[EventBridge: every 15 min] --> CHK[Lambda: fog-mode-checker]
    CHK <--> DDB
    CHK -->|forecast| OM[Open-Meteo visibility API]
    CHK -->|state change| SNS[SNS topic: fog-mode-alerts]
    SNS -->|email| INBOX[Alert inbox]
    CW[CloudWatch Logs, 7-day retention] -.- APIL
    CW -.- CHK
```

### AWS services used

| Service | Role in Fog Watch |
|---|---|
| **Amazon API Gateway (HTTP API)** | Public entry point for the page and the JSON API |
| **AWS Lambda** (2 functions, Python 3.13) | `fog-mode-api` serves the page and CRUD; `fog-mode-checker` runs the fog check |
| **Amazon DynamoDB** | `fog-mode-watches` table storing watch points and their last known risk state |
| **Amazon EventBridge** | Scheduled rule that triggers the checker every 15 minutes |
| **Amazon SNS** | `fog-mode-alerts` topic that emails alerts on state changes |
| **Amazon CloudWatch Logs** | Function logs with 7-day retention |
| **AWS SAM / CloudFormation** | Infrastructure as code (`template.yaml`) |

## Repository layout

```
fog-mode/
─── template.yaml          # SAM template: all AWS resources
─── src/
│   ─── fog.py             # Pure fog-risk and validation logic (no AWS calls)
│   ─── api.py             # HTTP handler: page, list, create, delete, admin check
│   ─── checker.py         # Scheduled handler: forecast check + SNS alerts
│   └── static/index.html  # Single-page frontend
─── tests/test_fog.py      # 34 unit tests (validation, fog logic, forecast parsing, API auth)
─── tools/local_server.py  # Local runner: same handlers, in-memory table, live forecasts
─── demo-video/            # Demo video (FogWatch-demo.mp4), slide builder script, screenshots
─── PRODUCT.md (assessment, positioning, roadmap), DEPLOYMENT.md (deploy, verify, recover)
─── WRITEUP.md, DEMO_SCRIPT.md, SUBMISSION.md, RESEARCH.md
```

## Limitations (please read before judging)

- **Forecast, not observation.** Alerts use Open-Meteo's *forecast* of visibility. They are not readings from a sensor at the location, and fog can form between forecast hours.
- **No transport data.** Fog Watch does not know about trains, buses, routes or departure times. It is a visibility monitor, not a commute planner.
- **Not deployed to AWS.** The SAM template is validated and built. The stack has not been deployed to the team's AWS account, so the live API, DynamoDB, EventBridge schedule and SNS email have not been tested in the cloud. The local runner substitutes an in-memory table and console output for SNS.
- **Alerts are at-least-once.** If the SNS publish succeeds but the follow-up database update fails, the alert can be sent again on the next run. A stored alert is never dropped.
- **Single shared admin key.** There are no user accounts. Anyone who can read the page can see every watch point's label and coordinates. Anyone with the admin key can change them.
- **Watch-point cap is checked, not enforced atomically.** Two simultaneous requests at the limit could both succeed. A conditional counter would fix this; it is not implemented.
- **Mobile is tested in browser emulation only**, not on physical devices.

## Reliability design (alert delivery)

Alerts use an outbox pattern, implemented in `src/checker.py`:

1. The new risk state and the alert text are written together to DynamoDB as `pendingAlert`.
2. The alert is published to SNS.
3. Only after SNS accepts it is `pendingAlert` removed.

If SNS fails, the alert stays stored and the next run delivers it before evaluating anything else. A watch point with an undelivered alert is not re-evaluated until that alert has gone out, so an older alert is never overwritten. The checker tests in `tests/test_checker.py` cover SNS failure and recovery, DynamoDB failure on one item, and Open-Meteo timeouts.

## Security

- **Writes need a key.** `POST` and `DELETE` return `401` unless the `X-Admin-Key` header matches the deployment's admin key. The comparison uses `hmac.compare_digest`. If the key is unset, writes are refused (fail closed).
- **The key is never stored in the repo.** It is a CloudFormation `NoEcho` parameter and reaches the function as an environment variable.
- **Input validation** on the server: label length, latitude and longitude ranges, finite numbers only, threshold bounds, and a 20-watch cap.
- **No secrets in the frontend.** The admin key lives in the browser's `sessionStorage` for the current tab only.
- **Least exposure:** the Lambda role is scoped to the one table and the one topic by SAM policy templates.
- **Known limits:** this is a single-owner demo. Alerts go to one configured address, so other people can't receive alerts from it. There's no per-user accounts or sign-in. Adding Cognito is the next step for multi-user use.

## Prerequisites

- An AWS account with the services above enabled, and an AWS CLI profile signed in.
- [AWS CLI v2](https://docs.aws.amazon.com/cli/latest/userguide/getting-started-install.html) and [AWS SAM CLI](https://docs.aws.amazon.com/serverless-application-model/latest/developerguide/install-sam-cli.html).
- Python 3.13 (for running the tests locally).

## Run locally (no AWS account needed)

```powershell
python -m pip install boto3
python tools/local_server.py --port 8080
```

Open http://127.0.0.1:8080/. This runs the same handler code as the deployed Lambdas, with two local stand-ins:

- DynamoDB is an in-memory table, so data is lost when the process stops.
- SNS prints alerts to the console. No email is sent.

Forecasts are fetched live from Open-Meteo. Use the local admin key from `tools/local_server.py` (`ADMIN_KEY`), or set your own with `$env:ADMIN_KEY`. The `/local/check` route runs one forecast check on demand. It exists only in the local runner, not the deployed API.

## Run the tests

```powershell
python -m pip install boto3
python -m unittest discover -s tests -v
```

The tests need no AWS access. They cover validation, the fog logic, the fetch parsing, and the API's authorization rules.

## Deploy

```powershell
sam build --use-container false
sam deploy --guided --region ap-south-1 --profile <your-profile>
```

When prompted:
- **AlertEmail:** the inbox that should receive alerts. Confirm the AWS SNS subscription email before alerts can arrive.
- **AdminKey:** a secret of at least 16 characters. Generate one, for example with `python -c "import secrets; print(secrets.token_urlsafe(24))"`, and keep it safe. Do not commit it.

After deploying, the stack output `AppUrl` is the page's address.

## Using the app

1. Open the `AppUrl`.
2. Enter the admin key in the **Admin key** field.
3. Add a watch point (or use **Use my location**), and set the alert threshold.
4. Wait for the next 15-minute check, or read the badge. Alerts arrive by email on state changes.

## Future scope

- Cognito sign-in and per-user watch points with per-user alert addresses (via SES or per-user SNS subscriptions).
- Real train or bus status feeds, so alerts reflect actual delays and not only forecast visibility.
- Route-level advice: "leave 25 minutes earlier" based on the connection time.

## Credits and acknowledgements

- Visibility data: [Open-Meteo](https://open-meteo.com/) (free, no key required).
- Built with AWS SAM, Lambda, API Gateway, DynamoDB, EventBridge and SNS.
- AI assistance: built with Claude (Anthropic) via Claude Code. See the AI disclosure in [SUBMISSION.md](SUBMISSION.md).
