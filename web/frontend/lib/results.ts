export type Limit = { observed: number | null; target: number };
type LimitKey = 'priority_recall' | 'shifted_f1' | 'coverage' | 'accepted_error' | 'queue_load' | 'shifted_ece' | 'median_ms' | 'parameters';
export type ResultsData = {
  sources: Record<string, { path: string; sha256?: string }>;
  cohorts: { name: string; auroc: number; macro_f1: number; ece: number; documents: number }[];
  external_baseline: { name: string; documents: number; trufor: number; trufor_interval: number[];
    residual: number; delta: number; delta_interval: number[]; recall: number; fpr: number }[];
  follow_up: { name: string; documents: number; dense: number; dense_sd: number; dense_seed42: number;
    residual: number; delta: number; delta_interval: number[]; recall: number; fpr: number }[];
  reliability: { bin: number; count: number; mean_probability: number; observed_fraction: number }[];
  constant_reliability: ResultsData['reliability'];
  risk: { confidence: number; coverage: number; accepted_error: number | null;
    review_count: number; edits_caught: number; false_flags: number }[];
  development_documents: number;
  pareto: { id: string; checkpoint_mib: number; median_ms: number; p95_ms: number; recall: number }[];
  review_budget: number;
  stress: { id: string; auroc: number; recall: number; fpr: number }[];
  stress_pairs: number;
  limits: Record<LimitKey, Limit>;
  published_shift: { coverage: number; accepted_error: number; binary_fpr: number; binary_recall: number };
};

export const stressConditions: Record<string, string> = {
  clean: 'Clean', 'blur-1': 'Blur 0.7 px', 'blur-2': 'Blur 1.6 px',
  'brightness-1': 'Low light 0.85', 'brightness-2': 'Low light 0.65',
  'jpeg-1': 'JPEG 78', 'jpeg-2': 'JPEG 42', 'random-occlusion-1': 'Random cover 1',
  'random-occlusion-2': 'Random cover 2', 'edit-occlusion-1': 'Edit cover 1', 'edit-occlusion-2': 'Edit cover 2',
};

const formatPercent = (value: number) => (value * 100).toLocaleString('en-US', { maximumFractionDigits: 2 }) + '%';
const formatScore = (value: number) => value.toFixed(4);
const formatCount = (value: number) => value.toLocaleString('en-US');

const limitDefinitions: { key: LimitKey; label: string; format: (value: number) => string; atLeast: boolean }[] = [
  { key: 'priority_recall', label: 'WildReceipt priority recall', format: formatPercent, atLeast: true },
  { key: 'shifted_f1', label: 'WildReceipt macro F1', format: formatScore, atLeast: true },
  { key: 'coverage', label: 'Development coverage', format: formatPercent, atLeast: true },
  { key: 'accepted_error', label: 'Development accepted error', format: formatPercent, atLeast: false },
  { key: 'queue_load', label: 'Estimated reviews per 1,000', format: formatCount, atLeast: false },
  { key: 'shifted_ece', label: 'WildReceipt ECE', format: formatScore, atLeast: false },
  { key: 'median_ms', label: 'Development CPU median', format: value => value + ' ms', atLeast: false },
  { key: 'parameters', label: 'Model parameters', format: formatCount, atLeast: false },
];

export type LimitOutcome = 'Met' | 'Missed' | 'N/A';

/** One row per study target, formatted for display; the static and interactive views share it. */
export function limitRows(limits: ResultsData['limits']) {
  return limitDefinitions.map(({ key, label, format, atLeast }) => {
    const { observed, target } = limits[key];
    const outcome: LimitOutcome = observed === null ? 'N/A'
      : (atLeast ? observed >= target : observed <= target) ? 'Met' : 'Missed';
    return { label, observed: observed === null ? 'Undefined' : format(observed),
      target: (atLeast ? '≥ ' : '≤ ') + format(target), outcome };
  });
}
