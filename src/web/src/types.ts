export interface HealthResponse {
  status: string;
  ready: boolean;
  service: string;
  version: string;
  data_mode: string;
  aci_state_as_of_date: string | null;
}

export interface BondListItem {
  bond_id: string;
  bond_type: string;
  issue_date: string;
  maturity_date: string;
  coupon_rate: number;
  frequency: number;
  day_count: string;
  sector: string;
  issuer_id: string;
  rating: string;
  liquidity_tier: string;
}

export interface BondsListResponse {
  aci_state_as_of_date: string;
  is_synthetic_data: boolean;
  bonds: BondListItem[];
}

export interface ComparableInfo {
  bond_id: string;
  trade_date: string;
  observed_spread_bps: number;
  adjusted_spread_bps: number;
  weight: number;
}

export interface IntervalSummary {
  level: number;
  spread_lower_bps: number | null;
  spread_upper_bps: number | null;
  price_lower: number | null;
  price_upper: number | null;
  status: string;
  calibration_source: string;
}

export interface ValuationPassport {
  bond_id: string;
  as_of_date: string;
  aci_state_as_of_date: string;
  method: string;
  interval_level: number;
  is_synthetic_data: boolean;
  inputs: Record<string, string | number | boolean>;
  point_spread_bps: number;
  baseline_spread_bps: number;
  point_clean_price: number;
  point_dirty_price: number;
  accrued_interest: number;
  modified_duration: number;
  dv01: number;
  price_status: "QUOTABLE" | "CAUTION" | "INDICATIVE_ONLY";
  decision: "QUOTE" | "QUOTE_WITH_CAUTION" | "MANUAL_REVIEW";
  reason_codes: string[];
  plain_reason: string;
  intervals: IntervalSummary[];
  comparables: ComparableInfo[];
  width_drivers: Record<string, number>;
  data_hash: string;
  model_hash: string;
  code_version_hash: string;
  generated_at: string;
}

export interface StressResponse {
  before: ValuationPassport;
  after: ValuationPassport;
  assumptions: string[];
}

export interface UncertaintyMetricRow {
  method: string;
  level: number;
  group: string;
  n: number;
  unbounded_n: number;
  coverage: number;
  mean_width_bps: number | null;
  winkler_score: number | null;
}

export interface RefusalPeriodRow {
  period: string;
  n: number;
  refused_n: number;
  refusal_rate: number;
  all_mae: number;
  accepted_mae: number | null;
  refused_mae: number | null;
  random_accepted_mae: number;
  error_reduction_vs_random: number | null;
  accepted_cov90: number | null;
  refused_cov90: number | null;
  accepted_width90: number | null;
}

export interface RefusalCurveRow {
  refusal_rate: number;
  accepted_n: number;
  accepted_mae: number;
  accepted_cov90: number;
  accepted_width90: number;
}

export interface ModelHealthResponse {
  is_synthetic_data: boolean;
  seed: number;
  aci_state_as_of_date: string;
  staleness_coef: number;
  calibration_sources: Record<string, Record<string, string>>;
  hashes: {
    data_hash: string;
    model_hash: string;
    code_version_hash: string;
  };
  obs_metrics: UncertaintyMetricRow[];
  truth_metrics: UncertaintyMetricRow[];
  refusal_period_summary: RefusalPeriodRow[];
  refusal_curve: RefusalCurveRow[];
}

export interface BatchRowError {
  row_number: number;
  field: string;
  reason: string;
}

export interface BatchResponse {
  is_synthetic_data: boolean;
  processed_count: number;
  error_count: number;
  passports: ValuationPassport[];
  errors: BatchRowError[];
}
