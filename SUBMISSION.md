# Submission checklist: Fog Watch (AWS Winter Hacks)

Source: the [official Winter Hacks page](https://www.wemakedevs.org/aws/winter) and [rules](https://www.wemakedevs.org/aws/winter/rules). Deadline: midnight IST, Sunday December 20, 2026.

## Requirements

| Requirement | Status | Notes |
|---|---|---|
| Team of 1–4, students in India, 18+ | Team to confirm | Each member registers on their own account |
| Student verification on AWS Builder Center | **Team action** | Mandatory. Can be done before or after submitting |
| Work started on or after Dec 17, 2026 | Confirm | Repo history must match the event dates |
| Uses AWS open-source tools or AWS services | Done in code | AWS SAM CLI (validate and build, shown in the video) and Lambda, API Gateway, DynamoDB, EventBridge, SNS in the template |
| Public repository | Done | https://github.com/Akula-Akshaya/fog-mode |
| Writeup (problem, build, where AWS fits) | Done | [WRITEUP.md](WRITEUP.md) |
| Demo video, under 3 minutes, on YouTube | Uploaded as Unlisted: https://youtu.be/OeiYRqp_XUE (about 2:05). YouTube's copyright check was still running at upload time | Local copy: [`demo-video/FogWatch-demo.mp4`](demo-video/FogWatch-demo.mp4) |
| AI tools listed in the writeup | Done | Claude (Anthropic) through Claude Code, in [WRITEUP.md](WRITEUP.md) |
| Submit through the event form before the deadline | **Team action** | Form link on the event page |

## Verification status

| Check | Result |
|---|---|
| Unit tests: `python -m unittest discover -s tests` | 42 tests, all pass (34 unit, 8 checker-workflow) |
| Template: `sam validate` | Valid SAM template |
| Build: `sam build --no-use-container` | Build Succeeded (ApiFunction, CheckerFunction) |
| Local end-to-end run with live Open-Meteo data | Works: create, check, timeline, and the no-data path (tests) |
| Browser check of the local app | Desktop and phone layouts render |
| Cloud deployment | **Not done.** The AWS account is not yet subscribed to the required services |
| Live API test, SNS email confirmation, live URL | **Not done**, blocked by the deployment |

**Live URL:** not deployed.

## Secrets and privacy check

- The admin key is not in the repository. It is kept outside the repo, in a file the app made for this session.
- Contact details are not in the repository.
- Re-run this check before each push: `git grep -n -E "AKIA|gho_|admin-key|@gmail"` (expected: no hits).

## Judging criteria self-check

| Criterion | How Fog Watch addresses it | Honest gap |
|---|---|---|
| Idea and impact | Visibility alerts for specific commute locations, with a six-hour timeline | Forecast-based; not live train status |
| Built on AWS | SAM CLI used and shown; Lambda, API Gateway, DynamoDB, EventBridge, SNS in the template | Cloud stack not deployed (account blocked) |
| Design and usability | Timeline against the user's limit; clear status states; responsive layout | Not tested on physical devices |
| Execution | 42 passing tests (including SNS-failure and retry); end-to-end local run on live data | No live cloud run |
| Demo video | Under 3 minutes, real screenshots and real command output | Screenshot-based, synthetic narration, no music |

## Final steps for the team

1. Watch the video at https://youtu.be/OeiYRqp_XUE, check the YouTube copyright status, and paste the link into the form.
2. Complete the Builder Center student verification.
3. Submit the form, with the repo link, the writeup, and the video link, before midnight IST.
4. If the AWS account is activated later, deploy with `sam deploy --guided`, test the live API and the SNS email, then update this checklist.
