# Deployment and recovery guide

**Status:** the template is validated and builds with the SAM CLI. **It has not been deployed to any AWS account.** The procedures below are written from the template, and the post-deploy checks must be run and recorded the first time the stack is deployed in a real account.

## 1. What gets created

All resources are defined in `template.yaml` (stack name suggested: `fog-watch`).

| Resource | Name | Purpose |
|---|---|---|
| DynamoDB table | `fog-mode-watches` | Watch points, state, forecast timeline, pending alerts. On-demand billing |
| SNS topic | `fog-mode-alerts` | Alert delivery |
| SNS email subscription | (created by the stack) | Sends alerts to `AlertEmail`. **Must be confirmed by clicking the link AWS emails** |
| Lambda | `fog-mode-api` | Serves the page and the JSON API (Python 3.13, 256 MB, 15 s timeout) |
| Lambda | `fog-mode-checker` | Scheduled forecast check (Python 3.13, 256 MB, 60 s timeout) |
| EventBridge Scheduler | created by `ScheduleV2` | Runs the checker every 15 minutes |
| API Gateway HTTP API | (created by the stack) | Public endpoint; `$default` stage, so the URL has no stage prefix |
| CloudWatch log groups | `/aws/lambda/fog-mode-api`, `/aws/lambda/fog-mode-checker` | 7-day retention |
| IAM roles | created by SAM for each function | Least privilege: table access for both functions, SNS publish for the checker |

The stack uses no VPC, NAT gateway, EC2 instance, or load balancer.

## 2. Parameters and configuration

| Name | Where it is set | Notes |
|---|---|---|
| `AlertEmail` | Deploy parameter | Address that receives alerts. The subscription must be confirmed |
| `AdminKey` | Deploy parameter (`NoEcho`, minimum 16 characters) | Required to add or delete watch points. Stored as the `ADMIN_KEY` environment variable of `fog-mode-api` |
| `TABLE_NAME` | Set by the template | Table name for both functions |
| `TOPIC_ARN` | Set by the template | Topic for the checker |

**Secrets:** `AdminKey` is a deploy-time secret. It is not written to the repository or to `samconfig.toml` (both are git-ignored). Lambda environment variables are encrypted at rest by AWS. The next version should move the key to SSM Parameter Store as a SecureString, or replace it with Cognito sign-in (see `PRODUCT.md`).

Generate a key locally, and keep it in a password manager:

```powershell
python -c "import secrets; print(secrets.token_urlsafe(24))"
```

## 3. Permissions needed to deploy

The deploying identity needs these actions, scoped to the stack and its resource-name prefixes. Do not use `AdministratorAccess`.

- **CloudFormation:** create, update, describe, and delete stacks named `fog-watch`, and read the template.
- **Lambda, API Gateway, DynamoDB, SNS, CloudWatch Logs, EventBridge Scheduler:** create, update, tag, and delete resources named `fog-mode-*`.
- **IAM:** create and delete roles and policies created by SAM for these functions, and `iam:PassRole` for the scheduler role SAM creates.
- **S3:** the SAM CLI uploads the Lambda packages to a bucket. Use a bucket you own (`--s3-bucket`) or let SAM create its managed bucket (`--resolve-s3`). Either needs bucket create and object put permissions.

Organisation-level service control policies can block any of these. If a call returns `OptInRequired`, `SubscriptionRequiredException`, or `AccessDenied` with an explicit deny, stop and ask the account owner. Do not work around it.

## 4. Deploy

```powershell
cd fog-mode
sam validate --template-file template.yaml --region ap-south-1
sam build --template-file template.yaml --use-container
sam deploy --template-file template.yaml --stack-name fog-watch --region ap-south-1 `
  --profile <your-profile> --resolve-s3 --capabilities CAPABILITY_IAM `
  --parameter-overrides AlertEmail=<you@example.com> AdminKey=<your-admin-key>
```

`--use-container` is the default, and needs Docker. Without Docker, `--no-use-container` works for this project because it has no third-party dependencies.

## 5. Verify after deploying (required before claiming it works)

Record the date, the account ID, the region, and the result of each step.

1. **Stack:** `aws cloudformation describe-stacks --stack-name fog-watch` shows `CREATE_COMPLETE` or `UPDATE_COMPLETE`.
2. **Confirm the SNS subscription:** click the link in the AWS email. Until then, no alerts are delivered.
3. **Page:** open the `AppUrl` output. The page loads and shows "No watch points yet".
4. **Read API:** `GET <AppUrl>api/watches` returns `200` and `{"watches": []}`.
5. **Write is protected:** `POST <AppUrl>api/watches` without the key returns `401`.
6. **Write works:** `POST` with `X-Admin-Key` returns `201`. Then `GET` lists the new watch point.
7. **Scheduler runs:** wait 15 minutes, or invoke `fog-mode-checker` manually. Its CloudWatch log has a `check_complete` line with `checked` ≥ 1.
8. **Alert path:** choose a threshold that forces a fog-risk state, wait for the check, confirm the email arrives, and confirm the log has `alert_sent`. Then confirm the item in DynamoDB no longer has `pendingAlert`.
9. **Clean up the test point** with `DELETE` (with the key).

Only after all of these pass can the team say the cloud deployment works.

## 6. Operations: what to look at

CloudWatch Logs Insights queries, against both log groups:

```
fields @timestamp, event, routeId, error
| filter level = "ERROR"
| sort @timestamp desc
```

```
fields @timestamp, event, checked, alerts, alertFailed, errors
| filter event = "check_complete"
| sort @timestamp desc
```

Events to watch:

- `alert_send_failed`: an alert is waiting for a retry. Repeated lines mean SNS or the subscription is failing.
- `forecast_fetch_failed`: Open-Meteo or network problem for one place.
- `claim_failed`, `watch_point_error`: DynamoDB problems. `claim_failed` means the place was not checked at all.
- `lock_lost`: a run's lock expired and another run took over. Occasional lines are expected after a slow run. Frequent lines mean the function is running too long; check the duration against the 60 s timeout.
- `lock_release_failed`: the lock will expire on its own after 5 minutes.
- `no_forecast_data`: the provider returned no values for the place.

`check_complete` carries the run counts: `checked`, `alerts`, `alertFailed`, `retried`, `fetchFailed`, `skipped` (locked or deleted during the run), `lostLock` and `errors`.

Public API responses (`GET /api/watches` without the admin key) return `"scope": "public"` and omit coordinates. Requests with the admin key return `"scope": "admin"`. Logs never contain the admin key.

**Missed runs:** if `check_complete` is absent for more than 30 minutes, the schedule or the checker is broken. Check the EventBridge Scheduler schedule and the checker's errors. Dead-letter queues and alarms are not yet in the template (see `PRODUCT.md`), so this check is manual until they are added.

## 7. Recovery procedures

- **Alert failed to send:** nothing to do. The alert stays in `pendingAlert` and the next run retries it. Confirm with the logs that `alert_sent` appears on a later run.
- **Alert delivered twice:** possible in two cases. (a) SNS accepted the message, but the follow-up database write failed; the alert is re-sent after the lock expires. (b) A run was slower than the 5-minute lock and another run took over while it was still sending; both may send. Delivery is at-least-once by design, and the alert is never dropped while the table is reachable.
- **A place stays locked:** a lock older than 5 minutes is ignored by the next run. If a place's `lockUntil` is in the future for longer than that, check the logs for `lock_release_failed` and `claim_failed`, and confirm the checker is running.
- **Open-Meteo unavailable:** affected locations keep their last state and `forecast_fetch_failed` is logged. Pages show the forecast as stale after 45 minutes.
- **Checker stopped:** fix the cause in the logs, then redeploy or invoke the function manually. Its next run catches up, because each run evaluates every watch point.
- **Admin key leaked:** redeploy with a new `AdminKey`. The old key stops working when the environment variable changes. Then delete any watch points you don't recognise.
- **Bad deployment:** `sam deploy` with the previous template, or `aws cloudformation rollback-stack` if an update is stuck.
- **Teardown:** `aws cloudformation delete-stack --stack-name fog-watch` removes the functions, the topic, the schedule and the API. **The DynamoDB table is retained** (`DeletionPolicy: Retain`), so the watch points survive. To delete the data as well, delete the table manually after confirming nothing needs it: `aws dynamodb delete-table --table-name fog-mode-watches`. Deleting the table is irreversible and needs the account owner's approval.
- **Scheduled checks stop when the stack is deleted.** The retained table keeps its data, but nothing checks it until the stack is deployed again.
- **Redeploying after a teardown fails while the retained table exists**, because the template names the table `fog-mode-watches`. Either delete the old table (see above) or import it into the new stack. This is untested; treat it as a risk until it has been tried in a real account.

## 8. Cost

Every resource is on pay-per-use pricing with low expected traffic. The checker runs about 2,900 times a month, and the API handles a handful of requests a day. Log retention is 7 days. The stack can run within the AWS free tier for a demo, but **this is an estimate, not a measured figure**. Check current prices in the AWS Pricing Calculator before you deploy, and set a budget alert.

## 9. Known gaps

- Single shared admin key. No user accounts. Anyone who can load the page can read place labels and their forecasts. Coordinates are returned only with the admin key. Labels are not private.
- The watch-point cap is checked with a scan, not enforced atomically.
- No reserved concurrency on the checker. The per-place lock already prevents double-sends, but reserving concurrency is a good second layer. It is not set because new accounts can be blocked from reserving it by account concurrency limits. Set it when the account allows it.
- The checker's DynamoDB permissions come from `DynamoDBCrudPolicy`, which is broader than the conditional updates it uses. Narrowing it to specific actions is a hardening step.
- No dead-letter queue or alarms in the template.
- Not tested in a real AWS account.
- Mobile layout tested in browser emulation only.
