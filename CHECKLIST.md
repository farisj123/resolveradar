# ResolveRadar verification checklist (26 Dec 2026)
Passed locally (tests 5/5 + live local server):
- Landing, radar animation, stats, KB (6 articles), demo users seeded
- Separate /signup /signin /forgot pages (200), already-registered 409,
  empty sign-in 400 clear message, PBKDF2 passwords, 30-day session
- AI triage classification, voice source ticket, duplicate guard 409
- User cannot solve (403), agent solves, solved -> KB article created
- Stats reflect real data; notifications created in-app
Unverified / blocked:
- GitHub new repo: connector create_repository 403 (app cannot create repos).
  Parent/Faris browser step: create public repo "resolveradar" under farisj123,
  then snapshot push-files from this folder.
- Live deploy: needs Render (or similar) account action in browser with the
  repo; render.yaml ready. Set ADMIN_EMAILS, BREVO_API_KEY, BREVO_SENDER_EMAIL
  in host env (never in code/chat).
- Brevo email: code ready, not configured on a live host yet.
- Web push: service worker + permission flow ready; sending needs VAPID keys.
- Voice: Web Speech API, browser-dependent (Chrome/Edge), not tested on Faris phone.
- SQLite persistence: free host disk may reset; attach disk/Postgres for production.
