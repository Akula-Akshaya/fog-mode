# Fog Watch: demo script (under 3 minutes)

**Current video: https://youtu.be/Rv01Xa7SD5c** (Unlisted), local copy [`demo-video/FogWatch-demo-v2.mp4`](demo-video/FogWatch-demo-v2.mp4), 1920Ã—1080, about 2 minutes 23 seconds. It was recorded before the visual redesign, so it shows the previous interface. The logic it describes still holds (69 tests, the public and admin split, forecast labels and age, the alert outbox and locks, and the not-deployed status). Re-record it before relying on it for the redesigned UI.

The earlier video, [`demo-video/FogWatch-demo.mp4`](demo-video/FogWatch-demo.mp4), is kept unchanged for the record. It shows 34 tests and an older UI, so do not submit it.

**How it was made, stated plainly:** the video is a sequence of real screenshots of the running local app, plus real output from the SAM CLI and the test runner. The narration uses a Windows text-to-speech voice (Microsoft Zira), not a human narrator. There is no background music. It is not a screen recording. The video shows the local run, not a deployed cloud service. The data on screen is live forecast data from Open-Meteo at the time of capture, so the values will differ on another day.

## Shot list (v2)

| Slide | Content | Source |
|---|---|---|
| 1 | Hook: fog can cut visibility before you leave | Slide |
| 2 | Product: a visibility monitor, not a transport tool | Slide |
| 3 | Live desktop app: Delhi in fog risk (4.7 km against a 6 km limit), Jaipur clear | Headless Edge screenshot of the running local app |
| 4 | Same page on a phone (390 px wide) | Headless Edge screenshot, rendered in a sized frame |
| 5 | Forecasts are not sensor readings; missing data is never clear; what is public | Slide |
| 6 | Alerts are stored before they are sent; the known duplicate gap | Slide |
| 7 | Architecture: API Gateway, Lambda, EventBridge, DynamoDB, SNS, one SAM template | Slide |
| 8 | Real output: `sam validate --lint`, `sam build`, and `Ran 69 tests ... OK` | Slide quoting real output |
| 9 | Not deployed to AWS; what the local run does; close | Slide |

## Talking points

- Weather apps show a city forecast. Fog Watch checks the places you leave from.
- Each bar is one forecast hour, coloured against your own limit.
- Forecasts are labelled as forecasts and show when they were checked. Older than 45 minutes, they are flagged as possibly stale.
- Missing data is shown as no data, never as clear.
- Alerts are sent on state change only. They are stored before sending and retried if the email service fails.
- Writes need an admin key. The public list omits coordinates.
- SAM validates and builds the template and both functions. The cloud deployment is not live.

## What to say about what is not shown

- The stack is not deployed to AWS, so the live API and the SNS email are not shown.
- Alerts in the local run print to the console. No email is sent.
- An alert can be sent twice in one failure case (the email is accepted, then the database write fails). The README explains this.
- The shared admin key is single-owner access control, not user accounts.

## Rebuilding the video

From the `fog-mode` folder, with ffmpeg on the PATH:

```powershell
powershell -NoProfile -ExecutionPolicy Bypass -File .\demo-video\build_video_v2.ps1
```

The script builds the slides from `demo-video/frames` (`v2_desktop.png`, `v2_mobile.png`), generates narration with Windows speech synthesis, and writes `demo-video/FogWatch-demo-v2.mp4`. The screenshots need the local server running (`python tools/local_server.py --port 8091`), with two watch points added and a check run. Earlier scripts and renders are kept for reference.

## YouTube

v2 is uploaded as **Unlisted**: https://youtu.be/Rv01Xa7SD5c. Title: "Fog Watch: visibility forecasts for places you leave from (AWS Winter Hacks demo)". Audience: not made for kids. The description states that the demo is a local run and the stack is not deployed.

The earlier upload, https://youtu.be/OeiYRqp_XUE, was set to Private, so its older "winter commute" title is no longer public. It shows 34 tests and should not be linked from the submission.
