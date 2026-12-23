# Tasks: Wiring the Dashboard to the Live API

## Serving bundle
- [ ] Export bundle from CGMacros train split + calibration quantiles + personalisation basis
- [ ] `/model/info` states training data, split, and evaluation link
- [ ] `/health` reports the real provider; mock fallback removed or loudly flagged

## Frontend
- [ ] API client with `NEXT_PUBLIC_API_BASE_URL`, typed against the contracts
- [ ] Patients, presets, predict, simulate from the API; hardcoded curve and heuristic what-if removed
- [ ] Loading / error / API-unreachable states; no fake-curve fallback
- [ ] Synthetic demo patients labelled; served-model provenance in footer

## Cleanup
- [ ] Retire or clearly demote the duplicate static dashboard
- [ ] Demo runner updated to match; README quick-start verified end to end

## Tests
- [ ] API contract tests for predict/simulate responses the frontend consumes
- [ ] Frontend build clean; backend CI green
- [ ] Manual check: API up = live curves, API down = honest unreachable state
