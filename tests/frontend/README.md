# Frontend headless tests (jsdom)

Headless automation for the deterministic client-side JavaScript: the entrants search
(`test_iscritti_ricerca.cjs`), the live-polling cursor
(`test_polling_cursore.cjs`), the X-challenge section of the competition form
(`test_x_challenge_section.cjs`), the help mode of `static/js/help-hints.js`
(`test_help_hints.cjs`: activator, «?» placement, bubble, once-per-screen
introduction as a real modal dialog, switch, no localStorage) and the score
digit that pops when it changes (`test_score_pop.cjs`: `segna` animates only
on a real change and replays, `pagehide` saves, only changed digits pop after
a reload of the same page, other page / stale save / denied storage stay
still).

## Run

```bash
cd tests/frontend
npm install      # installs jsdom locally (node_modules is gitignored)
npm test         # runs every suite listed in package.json, in order
```

Exit code is non-zero if any check fails; the summary lists every check.

> Note: this is a standalone Node toolchain, intentionally decoupled from the
> Python `pytest` suite; CI runs it as
> its own step. Run it after touching a script that has a suite here.
