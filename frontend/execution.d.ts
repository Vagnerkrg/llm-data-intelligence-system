export type ExecutionStatus =
  | "created" | "pending" | "queued" | "running" | "completed"
  | "failed" | "timeout" | "cancelled";

export type DashboardViewState =
  | "idle" | "loading" | "running" | "partial" | "completed"
  | "failed" | "timeout" | "unavailable" | "not_found" | "error"
  | "unknown";

export interface ExecutionDashboardConfig {
  executionPollIntervalMs?: number;
  executionPollMaxAttempts?: number;
}

export interface StatusView {
  status: ExecutionStatus | "unknown";
  rawStatus: string | null;
  label: string;
  tone: string;
  mark: string;
  terminal: boolean;
  nonTerminal: boolean;
}

export interface LifecycleStep {
  id: "created" | "running" | "final";
  label: string;
  state: "pending" | "active" | "done" | "failed" | "unknown";
}

export interface CognitiveStageView {
  id: string;
  label: string;
  state: "done" | "active" | "pending" | "failed" | "skipped" |
    "unknown";
  stateLabel: string;
  mark: string;
  startedAt: string | null;
  completedAt: string | null;
  durationMs: number | null;
}

export interface ExecutionProgress {
  completed: number;
  total: number;
  percent: number;
  label: string;
}

export interface DashboardError {
  key: string;
  status: number | null;
  message: string;
  correlationId: string | null;
  executionId: string | null;
  retryable: boolean;
}

export interface ExecutionDashboardState {
  viewState: DashboardViewState;
  executionId: string | null;
  execution: Record<string, unknown> | null;
  status: StatusView | null;
  lifecycle: LifecycleStep[];
  cognitiveState: Record<string, unknown> | null;
  stages: CognitiveStageView[];
  progress: ExecutionProgress | null;
  answer: string | null;
  metadataEntries: Array<{ key: string; value: string }>;
  resultMetadataEntries: Array<{ key: string; value: string }>;
  navigation: Array<{ id: string; label: string; href: string }>;
  error: DashboardError | null;
  cognitiveError: DashboardError | null;
  consistencyWarning: string | null;
  busy: boolean;
  refreshing: boolean;
  cancelling: boolean;
  canRefresh: boolean;
  canCancel: boolean;
  cancelSupported: boolean;
  polling: {
    active: boolean;
    attempts: number;
    maxAttempts: number;
    intervalMs: number;
    exhausted: boolean;
  };
  lastUpdatedAt: string | null;
  config: Readonly<{
    pollIntervalMs: number;
    maxPollAttempts: number;
  }>;
}

export interface ExecutionApiClient {
  getExecution(
    executionId: string,
    options?: { signal?: AbortSignal },
  ): Promise<unknown>;
  getCognitiveState(
    executionId: string,
    options?: { signal?: AbortSignal },
  ): Promise<unknown>;
  cancelExecution?(executionId: string): Promise<unknown>;
}

export interface ExecutionAuth {
  hasScope?(scope: string): boolean;
}

export interface ExecutionController {
  load(
    executionId: string | null,
    options?: { manual?: boolean; polling?: boolean },
  ): Promise<ExecutionDashboardState>;
  refresh(): Promise<ExecutionDashboardState>;
  cancel(): Promise<ExecutionDashboardState>;
  stop(): ExecutionDashboardState;
  dispose(): ExecutionDashboardState;
  getState(): ExecutionDashboardState;
  canCancel(): boolean;
}

export declare function validateConfig(
  raw?: ExecutionDashboardConfig,
): Readonly<{ pollIntervalMs: number; maxPollAttempts: number }>;
export declare function statusView(status: string): StatusView;
export declare function lifecycleState(status: string): LifecycleStep[];
export declare function formatTimestamp(
  value: string | null,
  locale?: string,
): string | null;
export declare function formatDuration(
  durationMs: number | null,
): string | null;
export declare function navigationLinks(
  executionId: string | null,
): Array<{ id: string; label: string; href: string }>;
export declare function createExecutionController(options?: {
  config?: ExecutionDashboardConfig;
  apiClient?: ExecutionApiClient | null;
  auth?: ExecutionAuth | null;
  onChange?: (state: ExecutionDashboardState) => void;
  setTimeout?: typeof setTimeout;
  clearTimeout?: typeof clearTimeout;
  AbortController?: typeof AbortController;
}): ExecutionController;
