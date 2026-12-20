# Fog Watch: demo script (under 3 minutes)

> **Status: the existing video is out of date.** [`demo-video/FogWatch-demo.mp4`](demo-video/FogWatch-demo.mp4) (about 2 minutes 5 seconds) was made before the latest changes. Its slides say **34 tests**, while the repository now has **62**. It also does not show the public/admin split, the stale-forecast warning, the outbox and locking, or the deployment-blocked status in detail. Re-recording is on hold until the team asks for it. This script describes the existing video and the points to cover in any re-recording.

**How it was made, stated plainly:** the video is a sequence of real screenshots of the running app, plus real output from the SAM CLI and the test runner. The narration uses a Windows text-to-speech voice (Microsoft Zira), not a human narrator. There is no background music. It is not a continuous screen recording. The video shows the local run, not a deployed cloud service.

## Shot list

| Slide | Time (approx.) | Content | Source |
|---|---|---|---|
| 1 | 0:00–0:15 | Hook: fog and the commute | Slide |
| 2 | 0:15–0:30 | Product: Fog Watch | Slide |
| 3 | 0:30–0:55 | Live desktop app: a fog-risk card and a clear card, with the six-hour timeline | Headless Edge screenshot of the running local app, using live Open-Meteo data |
| 4 | 0:55–1:10 | Mobile layout and the admin-key rule | Headless Edge screenshot, 390 px wide |
| 5 | 1:10–1:30 | Architecture: API Gateway, Lambda, EventBridge, DynamoDB, SNS | Slide, matching the README |
| 6 | 1:30–1:50 | AWS SAM CLI: validate and build, with the real output | Slide quoting real `sam` output |
| 7 | 1:50–2:00 | Tests: 34 pass (**stale: the repository now has 62**) | Slide quoting real test output from that time |
| 8 | 2:00–2:05 | Limits, next steps, close | Slide |

## Talking points

- Weather apps show a city forecast. Fog Watch checks the place you leave from.
- Each bar is one forecast hour, coloured against your own limit.
- Missing forecast data is shown as "No forecast data", never as "clear".
- Alerts are sent on state change only.
- Writes need an admin key. The public list hides coordinates; the admin sees them.
- Forecasts show their age. Older than 45 minutes, the card warns it may be stale.
- Alerts are stored before they are sent and retried if the email service fails.
- Overlapping checker runs are prevented with a per-place lock.
- SAM validates and builds the template and both functions. The cloud deployment is not live yet.

## What to say about what is not shown

- The stack is not deployed to AWS, so the live API and the SNS email are not shown.
- The alert shown in the local run was printed to the console, not emailed.
- Alerts can be duplicated in one failure case (email accepted, then the database write fails). The README explains this.
- The shared admin key is single-owner access control, not user accounts.

## Rebuilding the video

From the `fog-mode` folder, with ffmpeg on the PATH and the local server running on port 8080 (only needed to re-capture screenshots):

```powershell
powershell -NoProfile -ExecutionPolicy Bypass -File .\demo-video\build_video.ps1
```

The script builds the slides from `demo-video/frames`, generates narration with Windows speech synthesis, and writes `demo-video/FogWatch-demo.mp4`.

## YouTube upload

Uploaded as **Unlisted**: https://youtu.be/OeiYRqp_XUE. Its audience is set to "not made for kids". Its title and description match the project. The copyright check was still running at upload time. The team should watch the video before submitting.
