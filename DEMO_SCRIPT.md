# Fog Mode: Demo script (under 3 minutes)

Target length: about 2:40, leaving buffer. The demo must show where AWS fits, so every segment names a service on screen.

| Time | Screen | Say | Show |
|---|---|---|---|
| 0:00–0:15 | Title card (any slide) | "Fog Mode warns commuters before winter fog makes their commute dangerous." | Project name, team name |
| 0:15–0:35 | Browser: Fog Mode page | "This is Fog Mode, running on AWS. Anyone can see the watch points. Changing them needs the admin key." | Scroll the page, point at the admin key field |
| 0:35–1:05 | Page: add a watch point | "I'm adding my station. I give a name, use my location, and set the alert threshold to 1000 metres." | Fill the form, click **Use my location**, submit |
| 1:05–1:25 | Page: the new card | "The card shows the status. It's waiting for its first check, which runs every 15 minutes through EventBridge." | Badge: "Waiting for first check" |
| 1:25–1:50 | AWS console: EventBridge rule and Lambda | "EventBridge triggers the checker Lambda. It fetches the visibility forecast for each location, and saves the risk state in DynamoDB." | Rule `rate(15 minutes)`, `fog-mode-checker` function |
| 1:50–2:15 | Email inbox | "When fog risk starts, SNS sends an email. When it clears, a second email. No repeats." | Alert email on screen |
| 2:15–2:35 | Page: refresh, badge shows Fog risk or Clear | "The page shows the current status, with the lowest visibility expected in the next six hours." | Badge and the "lowest next 6h" line |
| 2:35–2:50 | Architecture diagram | "Lambda, API Gateway, DynamoDB, EventBridge, SNS, all defined in one SAM template. The code is on GitHub." | Diagram from the README, repo URL |

## Before recording

- [ ] Deploy and confirm the SNS subscription email.
- [ ] Add a watch point the night before, so the first check has already run.
- [ ] Pick a location where the forecast shows some low visibility, or lower the threshold so an alert fires. Don't fake the data.
- [ ] Hide the admin key, or enter it off camera.
- [ ] Close unrelated tabs and notifications.
- [ ] Record at 1080p. Upload to YouTube as **Unlisted**, check the link in a signed-out window, and keep it under three minutes.

## Recording checklist (screens and workflows)

1. The page: list, add form, admin key field.
2. Add a watch point, using location and threshold.
3. The EventBridge rule and the checker Lambda in the AWS console.
4. The alert email.
5. The architecture diagram.
