# Tasks: Wiring the Dashboard to the Live API

## Serving bundle
- [x] Export bundle from CGMacros train split + calibration quantiles + personalisation basis
- [x] `/model/info` states training data, split, and evaluation link
- [x] `/health` reports the real provider; mock fallback removed or loudly flagged

## Frontend
- [x] API client with `NEXT_PUBLIC_API_BASE_URL`, typed against the contracts
- [x] Patients, presets, predict, simulate from the API; hardcoded curve and heuristic what-if removed
- [x] Loading / error / API-unreachable states; no fake-curve fallback
- [x] Synthetic demo patients labelled; served-model provenance in footer

## Cleanup
- [x] Retire or clearly demote the duplicate static dashboard
- [x] Demo runner updated to match; README quick-start verified end to end

## Tests
- [x] API contract tests for predict/simulate responses the frontend consumes
- [x] Frontend build clean; backend CI green
- [x] Manual check: API up = live curves, API down = honest unreachable state
