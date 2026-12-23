"use client";

// Aegis dashboard. Every curve on this page comes from the live API
// (/predict and /simulate) for the inputs on screen. If the API is
// unreachable the page says so — there is no example-curve fallback.
// Demo patient profiles are synthetic; the served model is the CGMacros
// train-split ensemble described in the footer.

import React, { useCallback, useEffect, useMemo, useState } from "react";
import {
  api,
  API_BASE_URL,
  ApiUnreachableError,
  Health,
  MealPreset,
  ModelInfo,
  Patient,
  PredictResponse,
  ScenarioModifier,
  ScenarioResult,
} from "../lib/api";

type LoadState = "loading" | "ready" | "unreachable" | "error";

const DEGRADATIONS = ["D0", "D1_30m", "D1_60m", "D3", "D4", "D5", "D6", "D7"];

function Chart({
  baseline,
  scenario,
}: {
  baseline: PredictResponse;
  scenario: ScenarioResult | null;
}) {
  const width = 760;
  const height = 300;
  const pad = { l: 44, r: 12, t: 14, b: 30 };
  const all = [
    ...baseline.glucose,
    ...baseline.interval.lower,
    ...baseline.interval.upper,
    ...(scenario ? scenario.trajectory : []),
  ];
  const yMin = Math.max(40, Math.floor((Math.min(...all) - 10) / 10) * 10);
  const yMax = Math.min(400, Math.ceil((Math.max(...all) + 10) / 10) * 10);
  const x = (i: number) => pad.l + (i / 35) * (width - pad.l - pad.r);
  const y = (v: number) =>
    pad.t + (1 - (v - yMin) / Math.max(1, yMax - yMin)) * (height - pad.t - pad.b);
  const line = (vals: number[]) =>
    vals.map((v, i) => `${i === 0 ? "M" : "L"}${x(i).toFixed(1)},${y(v).toFixed(1)}`).join(" ");
  const band =
    line(baseline.interval.upper) +
    " " +
    baseline.interval.lower
      .map((v, i) => `L${x(35 - i).toFixed(1)},${y(baseline.interval.lower[35 - i]).toFixed(1)}`)
      .join(" ") +
    " Z";
  const ticks = [yMin, Math.round((yMin + yMax) / 2), yMax];
  return (
    <svg viewBox={`0 0 ${width} ${height}`} className="w-full" role="img"
      aria-label="Predicted glucose trajectory with conformal interval">
      {ticks.map((t) => (
        <g key={t}>
          <line x1={pad.l} x2={width - pad.r} y1={y(t)} y2={y(t)}
            stroke="var(--border-main)" strokeDasharray="3 4" />
          <text x={pad.l - 6} y={y(t) + 4} textAnchor="end" fontSize="11"
            fill="var(--text-muted)">{t}</text>
        </g>
      ))}
      {yMin < 180 && yMax > 180 && (
        <line x1={pad.l} x2={width - pad.r} y1={y(180)} y2={y(180)}
          stroke="#dc2626" strokeDasharray="6 4" opacity="0.6" />
      )}
      <path d={band} fill="var(--text-muted)" opacity="0.18" />
      <path d={line(baseline.glucose)} fill="none" stroke="var(--text-main)" strokeWidth="2.5" />
      {scenario && (
        <path d={line(scenario.trajectory)} fill="none" stroke="#2563eb"
          strokeWidth="2.5" strokeDasharray="7 4" />
      )}
      {[0, 60, 120, 180].map((m) => (
        <text key={m} x={x(m / 5 - (m === 0 ? 0 : 1))} y={height - 8}
          textAnchor="middle" fontSize="11" fill="var(--text-muted)">
          {m}m
        </text>
      ))}
    </svg>
  );
}

export default function Dashboard() {
  const [loadState, setLoadState] = useState<LoadState>("loading");
  const [errorMessage, setErrorMessage] = useState("");
  const [health, setHealth] = useState<Health | null>(null);
  const [modelInfo, setModelInfo] = useState<ModelInfo | null>(null);
  const [patients, setPatients] = useState<Patient[]>([]);
  const [presets, setPresets] = useState<MealPreset[]>([]);
  const [patientId, setPatientId] = useState("");
  const [presetId, setPresetId] = useState("");
  const [carbs, setCarbs] = useState(55);
  const [protein, setProtein] = useState(18);
  const [fat, setFat] = useState(14);
  const [fiber, setFiber] = useState(5);
  const [portion, setPortion] = useState(100);
  const [gT0, setGT0] = useState(122);
  const [degradation, setDegradation] = useState("D0");
  const [walk, setWalk] = useState(false);
  const [sequencing, setSequencing] = useState(false);
  const [prediction, setPrediction] = useState<PredictResponse | null>(null);
  const [scenarios, setScenarios] = useState<ScenarioResult[]>([]);
  const [busy, setBusy] = useState(false);

  const patient = useMemo(
    () => patients.find((p) => p.patient_id === patientId) ?? null,
    [patients, patientId]
  );

  const load = useCallback(async () => {
    setLoadState("loading");
    try {
      const [h, info, pats, pres] = await Promise.all([
        api.health(),
        api.modelInfo(),
        api.patients(),
        api.mealPresets(),
      ]);
      setHealth(h);
      setModelInfo(info);
      setPatients(pats);
      setPresets(pres);
      if (pats.length > 0) setPatientId((prev) => prev || pats[0].patient_id);
      setLoadState("ready");
    } catch (err) {
      if (err instanceof ApiUnreachableError) {
        setLoadState("unreachable");
      } else {
        setErrorMessage(err instanceof Error ? err.message : String(err));
        setLoadState("error");
      }
    }
  }, []);

  useEffect(() => {
    void load();
  }, [load]);

  const meal = useCallback(
    () => ({
      preset_id: presetId || null,
      carbs_g: carbs,
      protein_g: protein,
      fat_g: fat,
      fiber_g: fiber,
      amount_pct: portion,
      meal_type: "lunch" as const,
    }),
    [presetId, carbs, protein, fat, fiber, portion]
  );

  const runPrediction = useCallback(async () => {
    if (!patientId) return;
    setBusy(true);
    try {
      const t0 = new Date().toISOString();
      const modifiers: ScenarioModifier[] = [];
      if (portion !== 100) modifiers.push({ type: "portion", amount_pct: portion });
      if (walk) modifiers.push({ type: "walk", minutes: 15 });
      if (sequencing) modifiers.push({ type: "sequencing" });
      if (modifiers.length > 0) {
        const sim = await api.simulate({
          patient_id: patientId,
          t0,
          meal: { ...meal(), amount_pct: 100 },
          degradation,
          g_t0: gT0,
          scenarios: modifiers,
        });
        setPrediction(sim.baseline);
        setScenarios(sim.scenarios);
      } else {
        const pred = await api.predict({
          patient_id: patientId,
          t0,
          meal: meal(),
          g_t0: gT0,
          degradation,
        });
        setPrediction(pred);
        setScenarios([]);
      }
    } catch (err) {
      if (err instanceof ApiUnreachableError) {
        setLoadState("unreachable");
        setPrediction(null);
        setScenarios([]);
      } else {
        setErrorMessage(err instanceof Error ? err.message : String(err));
        setLoadState("error");
      }
    } finally {
      setBusy(false);
    }
  }, [patientId, meal, portion, walk, sequencing, degradation, gT0]);

  useEffect(() => {
    if (loadState === "ready" && patientId && !prediction) {
      void runPrediction();
    }
    // First prediction once the API and patients are loaded.
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [loadState, patientId]);

  const applyPreset = (id: string) => {
    setPresetId(id);
    const preset = presets.find((p) => p.preset_id === id);
    if (preset) {
      setCarbs(preset.carbs_g);
      setProtein(preset.protein_g);
      setFat(preset.fat_g);
      setFiber(preset.fiber_g);
    }
  };

  const numberField = (
    label: string,
    value: number,
    set: (v: number) => void,
    min: number,
    max: number
  ) => (
    <label className="block text-xs" style={{ color: "var(--text-secondary)" }}>
      {label}
      <input
        type="number"
        value={value}
        min={min}
        max={max}
        onChange={(e) => set(Number(e.target.value))}
        className="mt-1 w-full rounded-lg border px-2 py-1.5 text-sm"
        style={{
          borderColor: "var(--border-main)",
          background: "var(--bg-card)",
          color: "var(--text-main)",
        }}
      />
    </label>
  );

  return (
    <main className="mx-auto max-w-6xl px-4 py-8">
      <header className="mb-6">
        <h1 className="text-2xl font-semibold">Aegis — postprandial glucose forecast</h1>
        <p className="mt-1 text-sm" style={{ color: "var(--text-secondary)" }}>
          Research prototype, not a medical device. Curves below are live API
          predictions for synthetic demo patient profiles.
        </p>
      </header>

      {loadState === "loading" && (
        <div className="clean-card p-8 text-center text-sm">Contacting the API at {API_BASE_URL}…</div>
      )}

      {loadState === "unreachable" && (
        <div className="clean-card p-8 text-center">
          <h2 className="text-lg font-semibold">API unreachable</h2>
          <p className="mx-auto mt-2 max-w-xl text-sm" style={{ color: "var(--text-secondary)" }}>
            I can&apos;t reach the Aegis API at {API_BASE_URL}, so there&apos;s no
            prediction to show. I don&apos;t display example curves in its place.
            Start the backend locally (see the README quick start) or point{" "}
            <code>NEXT_PUBLIC_API_BASE_URL</code> at a hosted API.
          </p>
          <button
            onClick={() => void load()}
            className="mt-4 rounded-full px-5 py-2 text-sm font-medium"
            style={{ background: "var(--nav-active-bg)", color: "var(--nav-active-text)" }}
          >
            Retry
          </button>
        </div>
      )}

      {loadState === "error" && (
        <div className="clean-card p-8 text-center">
          <h2 className="text-lg font-semibold">Something went wrong</h2>
          <p className="mt-2 text-sm" style={{ color: "var(--text-secondary)" }}>{errorMessage}</p>
          <button
            onClick={() => void load()}
            className="mt-4 rounded-full px-5 py-2 text-sm font-medium"
            style={{ background: "var(--nav-active-bg)", color: "var(--nav-active-text)" }}
          >
            Retry
          </button>
        </div>
      )}

      {loadState === "ready" && (
        <>
          {health?.mock_fallback && (
            <div className="clean-card mb-4 p-4 text-sm" role="alert">
              <strong>Mock provider active:</strong> no model bundle is loaded on the
              API, so predictions are deterministic mock curves, not model output.
              Export the real bundle with <code>scripts/export_cgmacros_bundle.py</code>.
            </div>
          )}

          <div className="grid gap-4 lg:grid-cols-[320px_1fr]">
            <section className="clean-card space-y-4 p-5">
              <div>
                <label className="block text-xs" style={{ color: "var(--text-secondary)" }}>
                  Demo patient (synthetic profile)
                  <select
                    value={patientId}
                    onChange={(e) => setPatientId(e.target.value)}
                    className="mt-1 w-full rounded-lg border px-2 py-1.5 text-sm"
                    style={{ borderColor: "var(--border-main)", background: "var(--bg-card)", color: "var(--text-main)" }}
                  >
                    {patients.map((p) => (
                      <option key={p.patient_id} value={p.patient_id}>
                        {p.patient_id} — {p.group} (synthetic)
                      </option>
                    ))}
                  </select>
                </label>
                {patient && (
                  <p className="mt-2 text-xs" style={{ color: "var(--text-muted)" }}>
                    Age {patient.profile.age ?? "—"}, BMI {patient.profile.bmi ?? "—"},
                    HbA1c {patient.profile.hba1c ?? "—"}%. Invented profile for the demo;
                    no real participant data is served here.
                  </p>
                )}
              </div>

              <label className="block text-xs" style={{ color: "var(--text-secondary)" }}>
                Meal preset (example values, source-labelled by the API)
                <select
                  value={presetId}
                  onChange={(e) => applyPreset(e.target.value)}
                  className="mt-1 w-full rounded-lg border px-2 py-1.5 text-sm"
                  style={{ borderColor: "var(--border-main)", background: "var(--bg-card)", color: "var(--text-main)" }}
                >
                  <option value="">Custom meal</option>
                  {presets.map((p) => (
                    <option key={p.preset_id} value={p.preset_id}>
                      {p.name}
                    </option>
                  ))}
                </select>
              </label>

              <div className="grid grid-cols-2 gap-3">
                {numberField("Carbs (g)", carbs, setCarbs, 0, 300)}
                {numberField("Protein (g)", protein, setProtein, 0, 200)}
                {numberField("Fat (g)", fat, setFat, 0, 200)}
                {numberField("Fiber (g)", fiber, setFiber, 0, 100)}
                {numberField("Portion eaten (%)", portion, setPortion, 1, 300)}
                {numberField("Glucose at meal (mg/dL)", gT0, setGT0, 40, 400)}
              </div>

              <label className="block text-xs" style={{ color: "var(--text-secondary)" }}>
                Sensor degradation scenario
                <select
                  value={degradation}
                  onChange={(e) => setDegradation(e.target.value)}
                  className="mt-1 w-full rounded-lg border px-2 py-1.5 text-sm"
                  style={{ borderColor: "var(--border-main)", background: "var(--bg-card)", color: "var(--text-main)" }}
                >
                  {DEGRADATIONS.map((d) => (
                    <option key={d} value={d}>{d}</option>
                  ))}
                </select>
              </label>

              <div className="space-y-2 text-sm">
                <label className="flex items-center gap-2">
                  <input type="checkbox" checked={walk} onChange={(e) => setWalk(e.target.checked)} />
                  15-min post-meal walk <span className="text-xs" style={{ color: "var(--text-muted)" }}>(assumption-driven)</span>
                </label>
                <label className="flex items-center gap-2">
                  <input type="checkbox" checked={sequencing} onChange={(e) => setSequencing(e.target.checked)} />
                  Food sequencing <span className="text-xs" style={{ color: "var(--text-muted)" }}>(model-driven)</span>
                </label>
              </div>

              <button
                onClick={() => void runPrediction()}
                disabled={busy || !patientId}
                className="w-full rounded-full py-2.5 text-sm font-semibold disabled:opacity-50"
                style={{ background: "var(--nav-active-bg)", color: "var(--nav-active-text)" }}
              >
                {busy ? "Predicting…" : "Run prediction"}
              </button>
            </section>

            <section className="clean-card p-5">
              {!prediction && (
                <p className="py-16 text-center text-sm" style={{ color: "var(--text-secondary)" }}>
                  {busy ? "Waiting for the API…" : "Run a prediction to see the live curve."}
                </p>
              )}
              {prediction && (
                <>
                  <div className="mb-2 flex flex-wrap items-center justify-between gap-2">
                    <h2 className="font-semibold">180-minute forecast</h2>
                    <span className="rounded-full border px-3 py-1 text-xs font-medium"
                      style={{ borderColor: "var(--border-main)" }}>
                      Reliability: {prediction.reliability.label}
                    </span>
                  </div>
                  <p className="mb-3 text-xs" style={{ color: "var(--text-muted)" }}>
                    Solid: model trajectory. Shaded: nominal 90% conformal interval
                    (calibrated on separate CGMacros patients).
                    {scenarios.length > 0 && " Dashed blue: what-if scenario from /simulate."}
                  </p>
                  <Chart baseline={prediction} scenario={scenarios[0] ?? null} />
                  <div className="mt-4 grid grid-cols-2 gap-3 text-sm sm:grid-cols-4">
                    <div><div className="text-xs" style={{ color: "var(--text-muted)" }}>Peak</div>
                      <div className="font-semibold">{prediction.metrics.peak} mg/dL</div></div>
                    <div><div className="text-xs" style={{ color: "var(--text-muted)" }}>Time to peak</div>
                      <div className="font-semibold">{prediction.metrics.time_to_peak_min} min</div></div>
                    <div><div className="text-xs" style={{ color: "var(--text-muted)" }}>Mean 120–180</div>
                      <div className="font-semibold">{prediction.metrics.delayed_mean_120_180} mg/dL</div></div>
                    <div><div className="text-xs" style={{ color: "var(--text-muted)" }}>Personalisation</div>
                      <div className="font-semibold">
                        {prediction.personalisation.n_personal_meals} meals ({prediction.personalisation.prior})
                      </div></div>
                  </div>
                  {scenarios.map((s) => (
                    <p key={s.type} className="mt-3 text-sm" style={{ color: "var(--text-secondary)" }}>
                      <strong>{s.type}</strong> ({s.origin.replace("_", "-")}): peak{" "}
                      {s.delta_vs_baseline.delta_peak > 0 ? "+" : ""}
                      {s.delta_vs_baseline.delta_peak} mg/dL vs baseline.
                      {s.notes ? ` ${s.notes}` : ""}
                    </p>
                  ))}
                  <p className="mt-4 text-xs" style={{ color: "var(--text-muted)" }}>
                    {prediction.disclaimer}
                  </p>
                </>
              )}
            </section>
          </div>
        </>
      )}

      <footer className="mt-8 border-t pt-4 text-xs" style={{ borderColor: "var(--border-main)", color: "var(--text-muted)" }}>
        {modelInfo ? (
          <p>
            Served model: {modelInfo.model_architecture}. Trained on {modelInfo.training_data}.
            {modelInfo.evaluation_link && (
              <>
                {" "}Evaluation:{" "}
                <a className="underline" href={modelInfo.evaluation_link} target="_blank" rel="noreferrer">
                  results_cgmacros.json
                </a>
                .
              </>
            )}{" "}
            Demo patient profiles are synthetic. API: {API_BASE_URL}
          </p>
        ) : (
          <p>
            Served model provenance appears here once the API is reachable. Demo
            patient profiles are synthetic. API: {API_BASE_URL}
          </p>
        )}
      </footer>
    </main>
  );
}
