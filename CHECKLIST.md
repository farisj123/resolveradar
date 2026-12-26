# ResolveRadar verification checklist (26 Dec 2026)
Passed locally (tests 5/5 + live local server):
- Landing, radar animation, stats, KB (6 articles), demo users seeded
- Separate /signup /signin /forgot pages (200), already-registered 409,
  empty sign-in 400 clear message, PBKDF2 passwords, 30-day session
- AI triage classification, voice source ticket, duplicate guard 409
- User cannot solve (403), agent solves, solved -> KB article created
- Stats reflect real data; notifications created in-app
Unverified / blocked:
- GitHub: DONE 26 Dec 2026 https://github.com/farisj123/resolveradar (13 files).
- Live deploy: needs Render (or similar) account action in browser with the
  repo; render.yaml ready. Set ADMIN_EMAILS, BREVO_API_KEY, BREVO_SENDER_EMAIL
  in host env (never in code/chat).
- Brevo email: code ready, not configured on a live host yet.
- Web push: service worker + permission flow ready; sending needs VAPID keys.
- Voice: Web Speech API, browser-dependent (Chrome/Edge), not tested on Faris phone.
- SQLite persistence: free host disk may reset; attach disk/Postgres for production.

- 26 Dec fixes: empty/invalid forgot validation (frontend + API 400), mobile auth header wraps/truncates, KB search filters with empty state + live typing, stats auto-refresh every 15s and on tab return.
