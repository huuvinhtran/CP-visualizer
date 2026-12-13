// Kiểu dữ liệu của API (api/README.md) và trace v1 (engine/cpviz_engine/schema/trace-v1.schema.json).
// Mọi chuỗi trong đây là dữ liệu không tin cậy: chỉ hiển thị bằng text node của React.

export type Json = null | boolean | number | string | Json[] | { [k: string]: Json };

export interface VarValue {
  type: string;
  value: Json;
  kind: string;
  size?: number;
  used?: number;
  truncated?: boolean;
  summary?: string;
  arg?: boolean;
  target?: Json;
}

export interface Frame {
  func: string;
  line: number;
  locals: Record<string, VarValue>;
  locals_elided?: boolean;
}

export interface Step {
  step: number;
  line: number;
  func: string;
  depth: number;
  stack: Frame[];
  stack_truncated?: boolean;
  globals: Record<string, VarValue>;
  changed?: string[];
  stdout_len?: number;
  error?: string;
}

export type TraceStatus = "finished" | "step_limit" | "timeout" | "runtime_error" | "compile_error" | "tracer_error";

export interface Trace {
  version: number;
  code: string;
  input: string;
  status: TraceStatus;
  error: string | null;
  exit_code: number | null;
  stopped_line: number | null;
  stdout: string;
  stdout_truncated: boolean;
  notes?: string[];
  line_counts?: Record<string, number>;
  elapsed_s?: number;
  limits?: { max_steps?: number; time_limit_s?: number };
  steps: Step[];
}

export interface Technique {
  id: string;
  name: string;
  group: string;
  level: string;
  score?: number;
  evidence: { line: number; code?: string }[];
  reference?: string;
  primary?: boolean;
}

export interface Detection {
  techniques: Technique[];
  complexity?: { estimate?: string; loop_estimate?: string; notes?: string[] };
  max_level?: string | null;
}

export type RunState = "queued" | "running" | "done";

export interface RunResult {
  status: string; // ok | memory_limit | timeout | cpu_limit | output_limit | runtime_error | invalid_trace | ...
  trace_status: TraceStatus | null;
  has_trace: boolean;
  error?: string | null;
  exit_code?: number | null;
  stopped_line?: number | null;
  steps?: number | null;
  stdout_truncated?: boolean;
  elapsed_s?: number | null;
  program_stdout?: string | null;
  notes?: string[] | null;
  line_counts_top?: [number, number][] | null;
}

export interface RunView {
  id?: string;
  state: RunState;
  created_at?: string;
  finished_at?: string | null;
  std?: string;
  cached?: boolean;
  queue_position?: number | null;
  result: RunResult | null;
  techniques: Detection | null;
  detection_status?: string | null;
  trace_url: string | null;
  code?: string;
  stdin?: string;
}

export interface CreateRunResponse {
  id: string;
  state: RunState;
  cached: boolean;
  events_url: string;
  url: string;
}

export interface ShareCreated {
  slug: string;
  delete_token: string;
  url_path: string;
}

export interface ShareView {
  slug: string;
  created_at: string;
  run: RunView;
}

export interface AppConfig {
  max_code_bytes: number;
  max_stdin_bytes: number;
  max_steps: number;
  std_options: string[];
  default_std: string;
  runs_per_hour: number;
  shares_per_day: number;
  read_only: boolean;
  turnstile_site_key: string | null;
  engine_version: string;
  unshared_run_ttl_days: number;
  ai_enabled?: boolean;
  ai_per_day?: number;
}
