# Fog Watch

**Visibility alerts for the places you leave from.** Save a place, and Fog Watch checks the hourly visibility *forecast* for it every 15 minutes. It emails you when forecast visibility is likely to drop below your limit, and again when it recovers, so you can decide whether to leave earlier or wait.

Fog Watch is a visibility monitor. It does not know about trains, buses, routes or traffic. See [Limitations](#limitations-read-before-judging).

Built for the AWS Winter Hacks (WeMakeDevs x AWS Builder Center), theme: *Build for winter, run it on AWS.*

**Status:** the code is tested locally (64 automated tests). The AWS stack is validated and builds, but **it has not been deployed**. The AWS account is blocked by organisation-level restrictions. See [DEPLOYMENT.md](DEPLOYMENT.md).

## Features

- **Watch points:** a name, coordinates, and an alert limit (default 1000 m, allowed 100 m to 20 km).
- **Six-hour outlook:** each place shows the next six forecast hours as bars, coloured against your limit, with the lowest forecast visibility and when it occurs.
- **Forecast, labelled as such:** every card says "Forecast" and shows when it was last checked. Forecasts older than 45 minutes are flagged as possibly out of date.
- **Missing data is never "clear":** if the forecast has no visibility values, the card says so and keeps its last known state.
- **Alerts only when the state changes:** one email when fog risk starts and one when it clears. No repeats.
- **Alerts are not lost:** an alert is stored before it is sent and kept until the email service accepts it. See [Reliability](#reliability-of-alert-delivery).
- **Public read, admin-key writes:** anyone can see the list of place names and their forecasts. Adding or removing a place needs the admin key.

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

Resource names keep the `fog-mode-` prefix. The product is called Fog Watch.

### AWS services used (in the template)

| Service | Role |
|---|---|
| API Gateway (HTTP API) | Public entry point for the page and the JSON API |
| Lambda (2 functions, Python 3.13) | `fog-mode-api` serves the page and CRUD; `fog-mode-checker` runs the forecast check |
| DynamoDB | `fog-mode-watches` table: watch points, last forecast, alert state |
| EventBridge Scheduler | Runs the checker every 15 minutes |
| SNS | `fog-mode-alerts` topic; emails alerts to one address |
| CloudWatch Logs | Structured JSON log lines, 7-day retention |
| SAM / CloudFormation | Infrastructure as code in `template.yaml` |

## Repository layout

```
fog-mode/
├── template.yaml            # SAM template: all AWS resources
├── src/
│   ├── fog.py               # Pure logic: validation, visibility assessment, forecast age
│   ├── api.py               # HTTP handler: page, list (public or admin view), create, delete
│   ├── checker.py           # Scheduled handler: locking, forecast check, alert outbox
│   ├── log.py               # One JSON log line per event
│   └── static/index.html    # Single-page frontend
├── tests/
│   ├── test_fog.py          # Validation, fog logic, forecast parsing, API authorization
│   ├── test_checker.py      # Alert lifecycle, SNS/DynamoDB/Open-Meteo failures, concurrency
│   └── test_product.py      # Forecast age, log format, list privacy
├── tools/
│   ├── local_server.py      # Local runner: same handlers, in-memory table, live forecasts
│   └── fake_aws.py          # In-memory DynamoDB and SNS stand-ins (tests and local runner)
├── demo-video/              # Earlier demo video and its build script
├── PRODUCT.md               # Assessment, target user, roadmap, architecture
├── DEPLOYMENT.md            # Deploy, verify, operate and recover
├── FREE_HOSTING.md          # Free-hosting research (not implemented)
└── WRITEUP.md, DEMO_SCRIPT.md, SUBMISSION.md, RESEARCH.md
```

## Limitations (read before judging)

- **Forecast, not observation.** Alerts use Open-Meteo's *forecast* of visibility. They are not sensor readings at the location, and fog can form between forecast hours.
- **No transport data.** Fog Watch knows nothing about trains, buses, routes or departure times.
- **Not deployed to AWS.** The template validates and builds. The live API, DynamoDB, EventBridge schedule and SNS email have **not** been run in an AWS account. The local runner replaces DynamoDB with an in-memory table and SNS with console output, and sends no email.
- **Shared admin key, no user accounts.** One key controls all writes. Anyone can read place names and forecasts, but coordinates are shown only to someone with the admin key. Anyone with the key can add or delete places. This is single-owner access control, not multi-user authentication.
- **Place names are public.** Labels are shown to anyone who loads the page. Use a general label such as "Home" rather than a full street address.
- **The watch-point cap is not atomic.** The 20-place limit is checked with a scan before a write, so two simultaneous requests at the limit could both succeed.
- **Alerts are at-least-once.** If SNS accepts an alert but the follow-up database write fails, the same alert can be sent again after the lock expires. See [Reliability](#reliability-of-alert-delivery).
- **Mobile layout is checked in browser emulation only**, not on physical devices.

## Reliability of alert delivery

**Concurrency.** Before checking a place, a run claims it with a conditional DynamoDB update that sets a lock with an expiry of 5 minutes. Two overlapping runs cannot both check the same place. Every later write for that place is conditional on the lock still being held, so a run whose lock expired cannot overwrite the state of the run that took over.

**Outbox.** When the fog state changes, the new state and the alert text are written together as `pendingAlert`. The alert is published to SNS, and only after SNS accepts it is `pendingAlert` removed. If SNS fails, the alert stays stored and the next run sends it before evaluating anything new.

**What this guarantees, and what it does not:**

| Failure | Result |
|---|---|
| SNS unavailable | Alert kept; sent on a later run |
| Open-Meteo unavailable | Previous state kept; page shows the forecast as stale after 45 minutes |
| DynamoDB unavailable for one place | That place is skipped and logged; others continue |
| SNS accepts, then DynamoDB fails to clear `pendingAlert` | Alert is sent again after the lock expires (**duplicate possible**) |
| A run crashes mid-check | Lock expires after 5 minutes; the next run recovers |
| Overlapping scheduled runs | Second run skips the locked place; no duplicate |

Delivery is at-least-once with a duplicate window, not exactly-once. Exactly-once would need an email provider that accepts an idempotency key, which SNS email does not offer. The tests in `tests/test_checker.py` cover each row of this table, including the duplicate case.

## Security

- **Writes need a key.** `POST` and `DELETE` return `401` unless `X-Admin-Key` matches the deployment's admin key, compared with `hmac.compare_digest`. If the key is unset, writes are refused (fail closed).
- **Public view is redacted.** Without the key, `GET /api/watches` omits coordinates and internal alert and lock fields. With the key, it includes coordinates. Internal fields are never returned.
- **The key is not in the repo.** It is a CloudFormation `NoEcho` parameter and reaches the function as an environment variable. Lambda encrypts environment variables at rest. Note that anyone with console access to the function can read the variable.
- **Input validation** on the server: label length and characters, latitude and longitude ranges, finite numbers only, threshold bounds, and the 20-place limit.
- **Frontend:** the admin key is kept in `sessionStorage` for the current tab only. Place names and error messages are inserted with `textContent`, never as HTML. The few `innerHTML` templates contain only numbers, formatted times and fixed text.
- **Least exposure:** each function's role is limited by SAM policy templates to the one table, and the checker also to the one topic.
- **Not provided:** user accounts, sign-in, rate limiting, or audit of who made a change. These are the next steps before multi-user use (see [PRODUCT.md](PRODUCT.md)).

## Prerequisites

- Python 3.13 (tests and local runner).
- For deployment only: an AWS account, the AWS CLI and the AWS SAM CLI. See [DEPLOYMENT.md](DEPLOYMENT.md).

## Run locally (no AWS needed)

```powershell
python -m pip install boto3
python tools/local_server.py --port 8080
```

Open http://127.0.0.1:8080/. This runs the same handler code as the Lambda functions, with two local stand-ins:

- DynamoDB is an in-memory table. Data is lost when the process stops.
- SNS prints alerts to the console. No email is sent.

Forecasts are fetched live from Open-Meteo. The local admin key is the `ADMIN_KEY` default in `tools/local_server.py`; set your own with `$env:ADMIN_KEY` before starting. The `/local/check` route runs one forecast check on demand. It exists only in the local runner.

## Run the tests

```powershell
python -m pip install boto3
python -m unittest discover -s tests -v
```

The tests need no AWS access and no network. They use in-memory fakes from `tools/fake_aws.py`, so they exercise the real checker and handler code, but not real DynamoDB or SNS behaviour. That gap is listed under [Limitations](#limitations-read-before-judging).

## Validate and build

```powershell
sam validate --template-file template.yaml --region ap-south-1
sam build --template-file template.yaml --no-use-container
```

`--no-use-container` works because the project has no third-party dependencies. Use the container build if Docker is installed and you want an exact Lambda environment.

## Deploy (not yet done)

See [DEPLOYMENT.md](DEPLOYMENT.md) for the parameters, the IAM permissions needed, the checks to run after deploying, and recovery steps. Deployment has not been verified in an AWS account.

## Using the app

1. Open the page.
2. Open **Owner admin key** and enter the key. It is needed only to add or remove places.
3. Add a place, or use **Use my location**, and set the alert limit.
4. The card shows the outlook at once. Forecasts refresh every 15 minutes. Alerts arrive by email on state changes.

Times in the outlook are shown in your device's time zone, with the zone name. Alert emails give times in UTC.

## Future scope

- Cognito sign-in, per-user places, and per-user alert addresses.
- An observed-visibility source, so the app can report conditions and not only forecasts.
- Route-level advice based on the user's usual departure time.

Full roadmap and reasons: [PRODUCT.md](PRODUCT.md).

## Credits

- Visibility forecasts: [Open-Meteo](https://open-meteo.com/) (free, no key required).
- Built with AWS SAM, Lambda, API Gateway, DynamoDB, EventBridge and SNS.
- AI assistance: built with Claude (Anthropic) via Claude Code. See the AI disclosure in [SUBMISSION.md](SUBMISSION.md).
