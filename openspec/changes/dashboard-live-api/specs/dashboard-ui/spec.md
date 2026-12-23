# dashboard-ui Specification (delta)

## Purpose
The dashboard shows live model output from the API, with honest loading,
error, and unreachable states — never a fabricated curve presented as a
prediction.

## Requirements

### Requirement: Live Predictions
Trajectories, intervals, reliability labels, and what-if results shown in
the dashboard MUST come from `/predict` and `/simulate` responses for the
inputs on screen.

#### Scenario: Meal change
- **WHEN** the user changes meal macros and runs a prediction
- **THEN** the displayed curve MUST be the API response for those macros.

### Requirement: Honest Failure States
When the API is unreachable or returns an error, the dashboard MUST say so
explicitly and MUST NOT display example data as if it were a prediction.

#### Scenario: API down
- **WHEN** the API cannot be reached
- **THEN** an unreachable state is shown and no trajectory is presented as model output.

### Requirement: Served-Model Provenance
The dashboard MUST state what data the served model was trained on and link
its evaluation results. Demo patient profiles MUST be labelled synthetic.

#### Scenario: Footer provenance
- **WHEN** the dashboard loads
- **THEN** the served model's training data and evaluation link are visible without interaction.
