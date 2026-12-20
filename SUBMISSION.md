# Submission checklist: Fog Watch (AWS Winter Hacks)

Source: the [official Winter Hacks page](https://www.wemakedevs.org/aws/winter) and [rules](https://www.wemakedevs.org/aws/winter/rules). Deadline: midnight IST, Sunday December 20, 2026.

## Requirements

| Requirement | Status | Notes |
|---|---|---|
| Team of 1–4, students in India, 18+ | Team to confirm | Each member registers on their own account |
| Student verification on AWS Builder Center | **Team action** | Mandatory. Can be done before or after submitting |
| Work started on or after Dec 17, 2026 | Confirm | Repo history must match the event dates |
| Uses AWS open-source tools or AWS services | Designed in code, **not deployed** | AWS SAM CLI (validate and build) and Lambda, API Gateway, DynamoDB, EventBridge, SNS in `template.yaml` |
| Public repository | Done | https://github.com/Akula-Akshaya/fog-mode |
| Writeup (problem, build, where AWS fits) | Done | [WRITEUP.md](WRITEUP.md) |
| Demo video, under 3 minutes, on YouTube | **v2 uploaded as Unlisted: https://youtu.be/Rv01Xa7SD5c** (about 2:23), matching the current 62-test build. It was still processing and running YouTube's checks when uploaded, so confirm the copyright status before pasting the link. The earlier upload (https://youtu.be/OeiYRqp_XUE, titled "winter commute") is now **Private**, so it is not reachable by link. It showed 34 tests and an older UI and should not be submitted. Local copy: [`demo-video/FogWatch-demo-v2.mp4`](demo-video/FogWatch-demo-v2.mp4) | Earlier render kept as [`demo-video/FogWatch-demo.mp4`](demo-video/FogWatch-demo.mp4) |
| AI tools listed in the writeup | Done | Claude (Anthropic) through Claude Code, in [WRITEUP.md](WRITEUP.md) |
| Submit through the event form before the deadline | **Team action** | Form link on the event page |

## Verification status

Results from the latest run, on the current code:

| Check | Result |
|---|---|
| Automated tests: `python -m unittest discover -s tests` | 78 tests, all pass: validation/logic/API, checker workflow (alert lifecycle, outbox, locks, plain-language alert text), product (forecast age, logs, list privacy, admin key, image route) |
| Template: `sam validate --template-file template.yaml` | Valid SAM template |
| Build: `sam build --template-file template.yaml --no-use-container` | Build succeeded (ApiFunction, CheckerFunction) |
| Local run with live Open-Meteo data | Works: create, check, timeline, stale and no-data paths. A test place checked as Clear with a 4.7 km low |
| Browser walkthrough of the local app | Location states (denied, unavailable, timeout, unsupported, insecure page) with stubbed browser location; place search finds neighbourhoods such as Karmanghat with exact coordinates; add without key shows a clear hint; add with key works; plain-language status and summary; public list hides coordinates. Details in [QA_REPORT.md](QA_REPORT.md) |
| Phone test | Not yet done by the team. Plain http cannot use device location; search works. See QA_REPORT.md section 8 |
| Cloud deployment | **Not done.** The AWS account is blocked by organisation-level restrictions |
| Live API test, SNS email confirmation, live URL | **Not done**, blocked by the deployment |

**Live URL:** not deployed.

## Secrets and privacy check

- The admin key is not in the repository. It is in a local file outside the repository.
- Contact details are not in the repository.
- Re-run this check before each push: `git grep --cached -n -E "AKIA|gho_|admin-key|@gmail"`. Expected hit: this line in this file only, because it names the patterns.

## Judging criteria self-check

| Criterion | How Fog Watch addresses it | Honest gap |
|---|---|---|
| Idea and impact | Visibility alerts for saved places, with a six-hour forecast timeline. Positioned as a visibility monitor, not a transport tool | Forecast-based, not observed; no transport data |
| Built on AWS | SAM template for Lambda, API Gateway, DynamoDB, EventBridge, SNS; SAM validate and build pass | **Not deployed.** Account blocked |
| Design and usability | Plain-language verdicts for each place ("Reduced visibility possible between 5:30 AM and 8:30 AM tomorrow"), a generated summary, location and search with readable names, and technical values kept under Weather details. Sources and thresholds in [docs/WEATHER_METRICS.md](docs/WEATHER_METRICS.md) | Mobile checked in browser emulation only; device location needs https |
| Execution | 78 automated tests, including SNS failure and retry, concurrent runs, expired locks, deleted places, duplicate alert suppression and the custom-limit wording. Local end-to-end run on live data | No cloud run. Tests use in-memory fakes |
| Demo video | Real screenshots and real command output | **Out of date** (34 tests shown, earlier UI). Re-recording on hold |
| Documentation | README, PRODUCT, DEPLOYMENT, FREE_HOSTING, WRITEUP all state what is and is not verified | — |

## Final steps for the team

1. Check the YouTube copyright status of https://youtu.be/Rv01Xa7SD5c once processing finishes, and paste that link into the form.
2. The old video (https://youtu.be/OeiYRqp_XUE) is Private. Delete it if the team no longer needs it.
3. Complete the Builder Center student verification.
4. Submit the form, with the repo link, the writeup, and the video link, before midnight IST.
5. If the AWS account is activated later, follow [DEPLOYMENT.md](DEPLOYMENT.md): deploy, test the live API and the SNS email, then update this checklist.
