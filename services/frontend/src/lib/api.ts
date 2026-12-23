// Typed client for the Aegis API. Shapes mirror services/common/contracts.py.
// The API address is configurable so the same build works against a local
// backend in development and a hosted API later. There is deliberately no
// offline/example fallback data here: if the API is unreachable, callers
// show that state instead of a fabricated curve.

export const API_BASE_URL =
  process.env.NEXT_PUBLIC_API_BASE_URL ?? "http://localhost:8000";

export interface Health {
  status: string;
  service: string;
  inference_provider: string;
  bundle_loaded: boolean;
  mock_fallback: boolean;
  model_training_data: string;
  database_patients: number;
  disclaimer: string;
}

export interface ModelInfo {
  model_architecture: string;
  dataset_version?: string;
  training_data: string;
  training_split?: string;
  evaluation_link?: string;
  mock_fallback: boolean;
  limitations: string;
  disclaimer: string;
  [key: string]: unknown;
}

export interface Patient {
  patient_id: string;
  group: string;
  profile: {
    age: number | null;
    sex: string | null;
    bmi: number | null;
    hba1c: number | null;
    fasting_glucose: number | null;
    [key: string]: unknown;
  };
  [key: string]: unknown;
}

export interface MealPreset {
  preset_id: string;
  name: string;
  cuisine: string;
  carbs_g: number;
  protein_g: number;
  fat_g: number;
  fiber_g: number;
  calories: number;
  meal_type: string;
  source: string;
}

export interface MealInput {
  preset_id?: string | null;
  name?: string | null;
  carbs_g: number;
  protein_g: number;
  fat_g: number;
  fiber_g: number;
  amount_pct: number;
  meal_type: "breakfast" | "lunch" | "dinner" | "snack";
}

export interface IntervalBand {
  level: number;
  lower: number[];
  upper: number[];
  scenario: string;
}

export interface ForecastMetrics {
  peak: number;
  time_to_peak_min: number;
  delayed_mean_120_180: number;
  minutes_above_threshold: number;
  risk_flag: boolean;
}

export interface PredictResponse {
  horizon_min: number[];
  delta_glucose: number[];
  glucose: number[];
  interval: IntervalBand;
  metrics: ForecastMetrics;
  reliability: { label: "high" | "moderate" | "low"; reasons: string[] };
  personalisation: { n_personal_meals: number; method: string; prior: string };
  model: { version: string; dataset_version: string; feature_version: string };
  disclaimer: string;
}

export type ScenarioModifier =
  | { type: "portion"; amount_pct: number }
  | { type: "walk"; minutes: number }
  | { type: "sequencing" }
  | { type: "fat"; delta_g: number };

export interface ScenarioResult {
  type: string;
  origin: "model_driven" | "assumption_driven";
  trajectory: number[];
  interval: IntervalBand;
  metrics: ForecastMetrics;
  delta_vs_baseline: {
    delta_peak: number;
    delta_time_to_peak: number;
    delta_delayed_mean: number;
  };
  reliability: { label: string; reasons: string[] };
  notes?: string | null;
}

export interface SimulateResponse {
  baseline: PredictResponse;
  scenarios: ScenarioResult[];
  disclaimer: string;
}

export class ApiUnreachableError extends Error {
  constructor() {
    super(`API unreachable at ${API_BASE_URL}`);
    this.name = "ApiUnreachableError";
  }
}

async function request<T>(path: string, init?: RequestInit): Promise<T> {
  let response: Response;
  try {
    response = await fetch(`${API_BASE_URL}${path}`, {
      ...init,
      headers: { "Content-Type": "application/json", ...(init?.headers ?? {}) },
    });
  } catch {
    throw new ApiUnreachableError();
  }
  if (!response.ok) {
    throw new Error(`API ${path} returned ${response.status}`);
  }
  return (await response.json()) as T;
}

export const api = {
  health: () => request<Health>("/health"),
  modelInfo: () => request<ModelInfo>("/model/info"),
  patients: () => request<Patient[]>("/patients"),
  mealPresets: () => request<MealPreset[]>("/meal-presets"),
  predict: (body: {
    patient_id: string;
    t0: string;
    meal: MealInput;
    g_t0: number;
    degradation: string;
  }) =>
    request<PredictResponse>("/predict", {
      method: "POST",
      body: JSON.stringify(body),
    }),
  simulate: (body: {
    patient_id: string;
    t0: string;
    meal: MealInput;
    degradation: string;
    g_t0: number;
    scenarios: ScenarioModifier[];
  }) =>
    request<SimulateResponse>("/simulate", {
      method: "POST",
      body: JSON.stringify(body),
    }),
};
