# Submission checklist: Fog Mode (AWS Winter Hacks)

Source: the [official Winter Hacks page](https://www.wemakedevs.org/aws/winter) and [rules](https://www.wemakedevs.org/aws/winter/rules). Deadline: midnight IST, Sunday December 20, 2026.

## Requirements

| Requirement | Status | Notes |
|---|---|---|
| Team of 1–4, students in India, 18+ | Team to confirm | Each member registers on their own account |
| Student verification on AWS Builder Center | **Team action** | Mandatory. Can be done before or after submitting |
| Work started on or after Dec 17, 2026 | Confirm | Repo history must show the event dates |
| Uses AWS open-source tools or AWS services | Done in code | Lambda, API Gateway, DynamoDB, EventBridge, SNS, SAM |
| Public repository | **Pending** | See the GitHub section below |
| Writeup (problem, build, where AWS fits) | Drafted | [WRITEUP.md](WRITEUP.md) |
| Demo video, under 3 minutes, on YouTube | **Pending** | Script in [DEMO_SCRIPT.md](DEMO_SCRIPT.md). Upload as Unlisted |
| AI tools listed in the writeup | Done | Claude (Anthropic) via Claude Code, in [WRITEUP.md](WRITEUP.md) |
| Submit through the event form before the deadline | **Team action** | Form link on the event page |

## Deployment status

- [x] Code written and unit tested locally (28 tests pass).
- [x] SAM template validates and builds.
- [ ] **Blocked:** the AWS account isn't subscribed to the services the deployment needs (S3, CloudFormation, DynamoDB, Lambda, SNS, API Gateway return `OptInRequired` or `SubscriptionRequiredException`). This must be resolved in the AWS console before deploying.
- [ ] Live API tested after deployment.
- [ ] SNS email subscription confirmed.
- [ ] Live URL added below.

**Live URL:** *not yet deployed*

## GitHub

- [ ] Public repository created and code pushed.
- Repo: *pending*

## Judging criteria self-check

| Criterion | How Fog Mode addresses it | Honest gap |
|---|---|---|
| Idea and impact | Winter commute fog alerts, specific to saved locations | Forecast-based, not live train status |
| Built on AWS | Lambda, API Gateway, DynamoDB, EventBridge, SNS, SAM | Not yet deployed (blocked, see above) |
| Design and usability | Single page, status badges, location button | Not tested on phones |
| Execution | Unit-tested logic and auth | Live verification pending |
| Demo video | Script ready | Video not yet recorded |

## Final steps for the team

1. Resolve the AWS subscription block, then deploy with `sam deploy --guided` (see README).
2. Confirm the SNS email and check the live API.
3. Push the repo to a public GitHub repository and fill in the link above.
4. Record and upload the demo video.
5. Complete the Builder Center student verification and submit the form before midnight IST.
