# Fog Watch: product assessment, positioning, roadmap

Status: written 20 December 2026. Covers what exists today, who it is for, what to build next, and what needs external infrastructure before it can run as a real service.

## 1. Honest assessment of the current product

**What works, verified locally:** a user can save named places with a visibility limit. A scheduled check fetches Open-Meteo's hourly visibility *forecast*, marks each place as fog risk or clear, and sends an alert when that state changes. Alert delivery survives SNS failures through a stored outbox. 42 automated tests cover validation, the fog logic, the API's admin check, and the checker workflow.

**What does not work yet, or is not proven:**

- **No real users.** Anyone with the admin key owns the whole system. There are no accounts, so "my places" does not exist.
- **Public labels.** Anyone who opens the page can read every place's label and its forecast. Coordinates are now returned only with the admin key, but labels are still public and are not private data.
- **Never deployed.** The cloud path (API Gateway, Lambda, DynamoDB, EventBridge, SNS) has not run in AWS. The local runner substitutes an in-memory table and console output.
- **Stale data is flagged, not prevented.** Forecasts older than 45 minutes are marked, but nothing alerts an operator when the checker stops.
- **Operations are logs only.** Events are structured JSON, but there is no alarm, no dead-letter queue, and no dashboard.
- **Narrow value.** The product runs only in winter, and only tells the user something when fog is forecast. Most days it shows "clear", which is not enough to bring someone back.

Overall: a working prototype of the alert engine, not yet a product.

## 2. Target user and positioning

**Primary user:** someone who drives or rides a two-wheeler on a *fixed* early-morning route, in a fog-prone area during winter (for example, parts of north India). They already know their route and departure time, and they lose time or safety when visibility drops.

**Not the user:** people who want general weather, train passengers (we have no train data), or anyone outside a fog season.

**Recommended positioning:** *"Know if the fog will stop your morning drive — before you leave."* A visibility monitor for fixed places you leave from, not a commute planner.

**Honest repositioning:** the current "winter commute fog alerts" framing overstates what we can deliver. We can tell someone that forecast visibility at their starting point will be low. We cannot tell them their train is late, or that a road is actually foggy right now.

## 3. What would bring someone back

- A **morning check** that works before the user leaves: "Visibility at Home: 2.1 km at 07:30, improving after 09:00."
- **Season-long relevance:** a visible history of the last few weeks, so the user sees the pattern.
- **Trust:** timestamps on every forecast and a clear statement of when data is stale.

Without these, the product is a one-off alert the user forgets about.

## 4. Prioritised roadmap

Each item lists the user problem, why it matters, how it works, and whether it can be verified here.

| # | Item | User problem | How it works | Verifiable now? |
|---|---|---|---|---|
| 1 | **Stale-data warning** | "Is this still current?" | The page computes forecast age from `checkedAt` and marks anything older than 45 minutes as stale. The API returns `isStale` and `forecastAgeMinutes`. | **Yes**, implemented with tests |
| 2 | **Structured logs** | "Why did the check fail?" | Checker and API emit one JSON line per event with fields that can be filtered in CloudWatch. | **Yes**, implemented with tests |
| 3 | **Deployment and recovery guide** | "How do I deploy and recover this?" | A documented procedure: parameters, required IAM actions, rotation, teardown, and what to check after a failure. | **Yes** (documentation). Deploying it is not verifiable here |
| 4 | **User accounts (Cognito) and per-user places** | "Whose places are these?" | Cognito sign-in, a JWT authorizer on API Gateway, and every watch point keyed by owner. | **No**. Needs AWS, plus a Cognito setup I can't test here |
| 5 | **Per-user alert addresses** | "Who gets the email?" | SES with verified identities, or one SNS subscription per user. | **No**. Needs AWS and identity verification |
| 6 | **Dead-letter queue and alarms** | "Did the checker run last night?" | SQS dead-letter queue on the checker and a CloudWatch alarm on errors and missed runs. | **Partly**: template syntax only |
| 7 | **Atomic watch-point cap** | "Can two requests exceed the limit?" | A counter item updated with a conditional write, so the limit is enforced by DynamoDB. | **Partly**: logic tested with a fake table. Real DynamoDB behaviour is not tested |
| 8 | **Morning digest** | "What do I need before I leave?" | A scheduled summary per user, with the day's lowest visibility and its timing. | **No**. Needs per-user delivery first |
| 9 | **Observed-visibility source** | "Is it foggy right now?" | Add a station or METAR-type observation source where one is available for the user's location. | **No**. Needs a source with an acceptable licence and coverage |

Items 1–3 are done or documented in this change. Items 4–9 depend on AWS access, identity setup, or data sources we can't verify here.

## 5. Architecture for a deployable version

```
Browser ──HTTPS──► API Gateway (HTTP API, JWT authorizer)
                     │                    ▲
                     ▼                    │ Cognito user pool (sign-in)
                 Lambda: api  ──► DynamoDB: watches (PK owner, SK watchId)
                                     ▲
EventBridge (every 15 min) ──► Lambda: checker ──► Open-Meteo (forecast)
                                     │
                                     ├──► SNS / SES: per-user alert delivery
                                     ├──► SQS dead-letter queue (failed runs)
                                     └──► CloudWatch: logs, metrics, alarms
Secrets and settings: SSM Parameter Store (SecureString) for configuration
```

Key decisions:

- **Owner-scoped data.** The partition key is the owner, so a query can never return another user's places.
- **Authorizer, not a shared key.** API Gateway checks the Cognito token before the Lambda runs.
- **Outbox for alerts** (already implemented), plus a dead-letter queue for runs that fail outright.
- **Least-privilege IAM.** Each function gets only the table and topic it uses, which the SAM policy templates already provide.
- **No secrets in the template.** The admin key is replaced by Cognito in the deployable version. Until then it stays a `NoEcho` parameter.

## 6. What can be done now, and what needs external infrastructure

**Done now (local, verified):**

- Honest assessment, positioning, and this roadmap.
- Stale-data warning, with tests.
- Structured logs, with tests.
- Deployment and recovery guide, written and checked against the template.
- Checker-workflow and outbox tests, already in place.

**Needs external infrastructure (not verifiable here):**

- AWS deployment and an end-to-end test against real DynamoDB, EventBridge, and SNS.
- Cognito user pool, domain, and sign-in flow.
- SES identity verification, which needs a real email address and a DNS or inbox step.
- A real observed-visibility data source.
- Real-device mobile testing.

## Free hosting alternatives

I have not investigated alternatives in detail. Porting to another platform would mean rewriting the storage, scheduling, and email layers, which we can't verify here. I recommend staying on AWS and deploying once access is available. If AWS access is never granted, a free-tier alternative would need its own investigation and free-tier check before anyone relies on it.
