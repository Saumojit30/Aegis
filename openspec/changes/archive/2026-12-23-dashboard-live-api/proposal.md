# Wiring the Dashboard to the Live API

My dashboard currently shows a fixed example curve — I labelled it as
illustrative when I cleaned up the claims, but a demo that doesn't call the
model isn't much of a demo. Now that the model is trained and evaluated on
real CGMacros patients, I want the dashboard to show actual predictions
from the actual API: change the meal, watch the trajectory, interval, and
reliability label respond.

## What I'm building

1. **A serving bundle trained on real data.** The bundle the API loads today
   was trained on the synthetic demo set. I'll export a new bundle from the
   CGMacros training run — same architecture, trained on the train split
   (the split my reported numbers come from), with the personalisation
   basis and calibration quantiles from their proper splits. `/model/info`
   will state exactly what the served model was trained on.
2. **Frontend calls the API.** The Next.js dashboard fetches `/health`,
   `/patients`, `/meal-presets`, and posts to `/predict` and `/simulate`
   instead of computing curves in the browser. The hardcoded example
   trajectory and the heuristic what-if maths come out.
3. **Honest states.** Loading, error, and API-unreachable states are shown
   as what they are. If the API is down, the dashboard says so — it never
   falls back to a fake curve that looks like a prediction.
4. **Configurable API address.** `NEXT_PUBLIC_API_BASE_URL` so the same
   frontend works against localhost in development and a hosted API later.
5. **One dashboard, not two.** The static HTML copy under
   `services/backend/static/` duplicates the Next.js UI and drifts from it.
   I'll retire the duplicate and serve the Next.js build, or keep the
   static page only as a clearly-labelled offline shell — deciding during
   implementation based on what the demo runner needs.

## Choices I'm making

- **Served model = train-split model**, not retrained on all 45 patients.
  Retraining on everything would probably be slightly better, but then the
  served model wouldn't be the one my reported numbers describe. Keeping
  them identical is worth more.
- **Demo patients are synthetic profiles**, clearly labelled. I'm not
  putting real CGMacros participants' data behind a public dashboard.
- **Deployment is a separate decision.** Wiring works locally and against
  any hosted API via the env var; choosing and paying for hosting (the old
  Railway link is dead) isn't part of this change. Until then the Vercel
  page will show the honest API-unreachable state rather than fake data —
  or I point it at a hosted API when I pick one.

## Not in this change

API authentication and rate limiting (next, before any public deployment),
insulin simulation changes, and new visual design. This is plumbing and
honesty, not a redesign.

## How I'll know it's done

- Changing meal macros in the dashboard changes the curve via a real
  `/predict` response; what-if modifiers come from `/simulate` with their
  model-driven/assumption-driven labels intact.
- Killing the API produces a clear unreachable state, no fake curve.
- `/model/info` and the dashboard footer state the served model's training
  data and link the evaluation results.
- Frontend builds clean; backend tests and CI green.
