export type Account = { id: string; name: string; email: string };
export type Project = {
  id: string;
  name: string;
  demo: boolean;
  redact: boolean;
  retention_days: number | null;
  rules: Rules;
};
export type Rules = {
  enabled: boolean;
  auto_incidents: boolean;
  window_minutes: number;
  historical_windows: number;
  minimum_samples: number;
  error_rate_ratio: number;
  rate_floor: number;
  critical_count: number;
  service_count: number;
  cooldown_minutes: number;
};
export type Page<T> = { items: T[]; page: number; has_next: boolean };
export type LogRow = {
  id: string;
  timestamp: string;
  severity: string;
  message: string;
  service: string | null;
  environment: string | null;
  exception_type: string | null;
  fingerprint: string | null;
};
export type Log = LogRow & {
  ingested_at: string;
  stack_trace: string | null;
  request_id: string | null;
  original: string;
  metadata: Record<string, unknown>;
  inferred: Record<string, string>;
};
export type Group = {
  fingerprint: string;
  count: number;
  first_seen: string;
  last_seen: string;
  severity: string;
  services: string[];
  environments: string[];
  exception_type: string | null;
  message: string;
  logs: LogRow[];
};
export type Status = "Open" | "Investigating" | "Resolved";
export type Incident = {
  id: string;
  title: string;
  description: string;
  severity: string;
  status: Status;
  fingerprint: string | null;
  created_at: string;
  updated_at: string;
  resolved_at: string | null;
  resolution_notes: string | null;
};
export type IncidentDetail = Incident & {
  activity: {
    id: number;
    actor: string;
    body: string;
    kind: string;
    created_at: string;
  }[];
  logs: LogRow[];
};
export type Counts = {
  total: number;
  errors: number;
  critical: number;
  rate: number;
};
export type Analytics = {
  current: Counts;
  previous: Counts;
  severity: { severity: string; count: number }[];
  series: { time: string; total: number; errors: number }[];
  services: { service: string; count: number }[];
  groups: { fingerprint: string; message: string; count: number }[];
  critical: LogRow[];
  incidents: Incident[];
  open_incidents: number;
};
