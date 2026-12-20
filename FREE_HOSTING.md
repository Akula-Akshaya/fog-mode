# Free hosting alternatives for Fog Watch

**Status: research only.** Nothing here was signed up for, deployed, or tested. Free-tier numbers come from search snippets and third-party summaries, not from the providers' current pricing pages. **Check every number on the provider's official page before relying on it.** Where sources disagreed, that is noted.

## What Fog Watch needs from a host

| Need | Why | Requirement |
|---|---|---|
| Persistent store | Watch points, forecast timeline, alert state | A small database with durable writes |
| Scheduled job | Forecast check every 15 minutes | A cron-style trigger that runs at least every 15 minutes |
| Outbound HTTPS | Open-Meteo forecast calls | Reach external APIs |
| Email delivery | Alerts to users | An email API or SMTP relay with a free allowance |
| Public HTTPS | Page and JSON API | A stable URL with TLS |

The AWS design uses DynamoDB, EventBridge, Lambda, API Gateway and SNS for these. A free alternative has to cover all five.

## Options compared

### 1. Cloudflare Workers + D1 + Cron Triggers (best fit on paper)

- **Covers:** public HTTPS and the API (Workers), persistent SQLite (D1), scheduled handler (Cron Triggers). One platform for four of the five needs.
- **Free-tier limits reported:** about 100,000 Worker requests a day, 10 ms CPU time per request, and Cron Triggers that run up to 15 minutes per invocation. D1 free allowances are about 5 million row reads a day.
- **Limitations:**
  - **Sources disagree on the free Cron Trigger count.** One reported 5 per account, another table showed a much larger figure. Verify before choosing.
  - **D1 enforcement changes on 1 September 2026**, according to a Cloudflare changelog entry in the search results: queries fail once an account exceeds the daily row read or write limit. Our load is tiny, but this must be checked against the current limits page.
  - **CPU time:** the checker makes about 20 outbound fetches per run. A 10 ms CPU budget per request may be tight, and this has not been measured.
  - **Email is not included.** Workers cannot send email on their own, so an external email API is needed (see section 4).
- **Effort:** a rewrite of `src/api.py` and `src/checker.py` into JavaScript or TypeScript, plus a D1 schema. The pure logic in `src/fog.py` would need porting as well.

### 2. Supabase (Postgres) + pg_cron or an external cron

- **Covers:** persistent Postgres database and, with an external trigger, scheduled jobs. Hosting of the API would still need another platform.
- **Free-tier limits reported:** 2 active projects and 500 MB database size. **Free projects are paused after a week of too little database activity.**
- **Limitations:**
  - **Pausing is the main risk.** A paused project stops the checker until someone restores it. The community workaround of a keep-alive ping is not an official Supabase feature. The search results were community-sourced on this point.
  - Scheduling inside the database (pg_cron) and calling out to Open-Meteo needs an extension such as pg_net, which must also be checked on the free plan.
- **Effort:** moderate. The Python logic could stay Python, but the store moves from DynamoDB to Postgres.

### 3. Oracle Cloud Always Free (a small always-on VM)

- **Covers:** everything, on one machine. A VM can run the API, a systemd timer for the checker, and a local SQLite or Postgres database.
- **Free-tier limits reported:** Always Free Arm compute (Ampere A1, up to 24 GB memory split across VMs) and two small AMD VMs, plus a database allowance. Limits are documented as "Always Free" resources.
- **Limitations:**
  - **Idle reclamation:** Oracle can reclaim compute instances that show very low usage. Reported as a risk, not verified for this use.
  - **Sign-up requires identity verification with a payment card** according to general knowledge of the provider; this was not confirmed in the search results and must be checked. Using a card creates a billing account, which conflicts with the team's rule of not changing billing, so this option needs the account owner's explicit decision before anyone signs up.
  - **Ops burden:** the team patches the OS, runs TLS, and monitors the box. This is the opposite of the managed AWS design.
- **Effort:** highest operational effort, lowest code change. The Python code runs as-is behind a reverse proxy.

### 4. GitHub Actions scheduled workflow (not a host)

- **Covers:** scheduled jobs only. It is not a server and has no database.
- **Free-tier limits reported:** free on standard runners in public repositories. The shortest interval is every 5 minutes, but runs can be delayed by several minutes, and reports of delays of hours exist.
- **Limitations:** scheduled workflows in a public repository are disabled after 60 days without repository activity. Delays make it unsuitable as the only checker for time-sensitive alerts.
- **Verdict:** a possible backup trigger, not a primary host.

### 5. Email delivery options (needed by options 1–3)

| Service | Free allowance reported | Notes |
|---|---|---|
| Brevo | 300 sends a day | Sends include a "Sent with Brevo" footer that the free plan cannot remove. Daily cap, not monthly |
| Resend | 100 emails a day and 3,000 a month | Sending pauses at the limit rather than billing overage, according to one 2026 review |

Either one needs a verified sender domain or address, which needs a DNS or inbox step that a free host does not do for us.

## Comparison summary

| Option | Persistent DB | Scheduler | Public HTTPS | Email needs external service | Main risk | Code change |
|---|---|---|---|---|---|---|
| Cloudflare Workers + D1 | Yes (D1) | Yes (Cron Triggers) | Yes | Yes | CPU budget, D1 limit enforcement, cron allowance count | High (rewrite) |
| Supabase + external trigger | Yes (Postgres) | Only with external trigger or pg_cron | No (needs another host) | Yes | Project pausing | Medium |
| Oracle Always Free VM | Yes (local) | Yes (systemd timer) | Yes (own proxy) | Yes | Ops burden, idle reclamation, sign-up verification | Low |
| GitHub Actions | No | Yes, delayed | No | Yes | Delays, 60-day disable | Low, but not a host |

## Recommendation

1. **Keep AWS as the primary target.** It is already designed, validated and documented, and its only blocker is account access.
2. **If AWS is never available, evaluate Cloudflare Workers + D1 first.** It covers all four runtime needs on one platform, but it needs a rewrite. Before any rewrite, check the Cron Trigger allowance and the D1 limit rules on the official pages.
3. **Do not sign up for anything without the account owner's decision.** Any provider that asks for a payment card or changes billing is outside the team's rules and needs explicit approval first.
4. **Email needs its own free service in every option.** Brevo's 300 a day is the larger daily allowance, with a visible footer. Resend's 3,000 a month is the larger monthly allowance.

## Before anyone relies on these numbers

- Open each provider's official pricing and limits page and record the date checked.
- Confirm whether the provider needs a payment card at sign-up.
- Run the checker's workload (about 20 outbound fetches every 15 minutes) against the free tier and measure it.
- Confirm the email provider's sender-verification steps.
