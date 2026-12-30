export type AgentStatus =
  | "pending"
  | "running"
  | "completed"
  | "failed";

export type RunStatus =
  | "idle"
  | "queued"
  | "running"
  | "validating"
  | "completed"
  | "failed";

export interface TestSuiteResult {
  name: string;
  passed: boolean;
  tests_run: number;
  failures: number;
  errors: number;
  skipped: number;
  exit_code: number | null;
  stdout: string;
  stderr: string;
  reason: string;
}

export interface SmokeTestResult {
  passed: boolean;
  exit_code: number | null;
  stdout: string;
  stderr: string;
  reason: string;
}

export interface ValidationResult {
  passed: boolean;

  tests_run: number;
  failures: number;
  errors: number;
  skipped: number;

  exit_code: number | null;
  stdout: string;
  stderr: string;
  reason: string;

  backend: TestSuiteResult | null;
  integration: TestSuiteResult | null;
  smoke: SmokeTestResult | null;
}

export interface Agent {
  id: string;
  name: string;
  role: string;
  status: AgentStatus;
}

export interface LogEntry {
  id: string;
  timestamp: string;
  agent: string;
  message: string;
}

export interface ExecutionState {
  runStatus: RunStatus;
  agents: Agent[];
  logs: LogEntry[];
  validation: ValidationResult | null;
}