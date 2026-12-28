# ResolveRadar — AI Triage & SLA Risk Desk

<p><img src="static/logo.svg" alt="ResolveRadar logo" width="96" height="96"></p>

**By Faris Ali Javed** · © 2026 Faris Ali Javed. All rights reserved.

A genuinely different AI IT helpdesk from IT Pilot (Project 1). IT Pilot is a
classic ticket system; ResolveRadar is built around three ideas:

1. **🎙 Voice & chat triage** — speak (Web Speech API, en-GB) or use guided
   chat intake; AI classifies category, P1–P4 priority, sentiment, team and SLA.
2. **📡 SLA Risk Radar** — every open ticket gets a 0–100 breach-risk score
   (priority + elapsed SLA + sentiment), the queue sorts by risk, and similar
   open tickets trigger a possible-major-incident alert.
3. **🩹 Knowledge-base self-heal** — matching fixes are offered *before* a
   ticket is created; deflections are counted, and solved tickets can become
   new KB articles so the same issue self-heals next time.

## Features
- Separate sign-up / sign-in / forgot-password pages; PBKDF2-hashed passwords,
  30-day sessions, already-registered detection, 6-digit reset codes.
- Stored users/tickets in SQLite; duplicate-ticket guard; only agent/admin can
  solve, owner can reopen; in-app notification centre.
- Real statistics: open, at-risk, self-healed, users, solved, MTTR.
- Email updates via Brevo API when `BREVO_API_KEY` + `BREVO_SENDER_EMAIL` are
  set (never a personal mailbox). Web-push service worker included; push
  sending needs VAPID keys on the server (stated honestly in the UI).
- Professional dark radar design, mobile + desktop, PWA manifest.
- Stdlib-only Python — deploys free on Render (`render.yaml`).

## Demo accounts
- User: `demo@resolveradar.app` / `DemoUser2026!`
- Agent: `agent@resolveradar.app` / `DemoAgent2026!`

## Run locally
```bash
python app.py          # http://localhost:8000
python -m pytest tests -q   # or: python -m unittest discover tests
```

## Honest limits
SQLite on a free host without a persistent disk resets on redeploy — attach a
disk or Postgres for production. Voice recognition depends on the browser
(Chrome/Edge). AI classification is explainable rule-based scoring, not a
hosted LLM.
