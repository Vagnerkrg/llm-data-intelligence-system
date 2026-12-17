/* Cognitive Trace Visualization types — issue #107. */

export type TraceViewState =
  | "idle" | "loading" | "ready" | "empty" | "partial"
  | "unavailable" | "not_found" | "error" | "unknown";

export type TraceEventState =
  | "done" | "active" | "pending" | "failed" | "skipped" | "unknown";

export interface TraceConfigInput {
  tracePollIntervalMs?: number;
  tracePollMaxAttempts?: number;
  traceMaxEvents?: number;
}

export interface TraceConfig {
  readonly pollIntervalMs: number;
  readonly maxPollAttempts: number;
  readonly maxEvents: number;
}

export interface MetadataEntry {
  key: string;
  value: string;
}

export interface TraceEventModel {
  readonly key: string;
  readonly eventId: string | null;
  readonly sequence: number;
  readonly executionId: string;
  readonly eventType: string | null;
  readonly timestamp: string | null;
  readonly component: string | null;
  readonly stage: string | null;
  readonly stageId: string | null;
  readonly category: string;
  readonly status: string | null;
  readonly state: TraceEventState;
  readonly stateLabel: string;
  readonly mark: string;
  readonly tone: string;
  readonly durationMs: number | null;
  readonly correlationId: string | null;
  readonly metadataEntries: MetadataEntry[];
}

export interface TraceErrorModel {
  readonly key: string;
  readonly errorId: string | null;
  readonly executionId: string;
  readonly timestamp: string | null;
  readonly component: string | null;
  readonly stage: string | null;
  readonly stageId: string | null;
  readonly severity: string | null;
  readonly errorType: string | null;
  readonly message: string;
  readonly recoverable: boolean;
  readonly metadataEntries: MetadataEntry[];
}

export interface TraceMetricModel {
  readonly name: string | null;
  readonly value: number | null;
  readonly unit: string | null;
  readonly timestamp: string | null;
  readonly component: string | null;
  readonly type: string | null;
}

export interface TraceModel {
  readonly executionId: string;
  readonly status: string;
  readonly startedAt: string | null;
  readonly finishedAt: string | null;
  readonly durationMs: number | null;
  readonly correlationId: string | null;
  readonly events: TraceEventModel[];
  readonly totalEvents: number;
  readonly truncated: boolean;
  readonly errors: TraceErrorModel[];
  readonly metrics: TraceMetricModel[];
}

export interface TraceGroup {
  readonly id: string;
  readonly label: string;
  readonly kind: "stage" | "category";
  readonly events: TraceEventModel[];
  readonly state: TraceEventState;
  readonly stateLabel: string;
  readonly mark: string;
  readonly tone: string;
}

export interface TraceErrorView {
  readonly key: string;
  readonly status: number | null;
  readonly message: string;
  readonly correlationId: string | null;
  readonly executionId: string | null;
  readonly retryable: boolean;
}

export interface TraceState {
  readonly viewState: TraceViewState;
  readonly executionId: string | null;
  readonly trace: TraceModel | null;
  readonly status: string | null;
  readonly terminal: boolean;
  readonly nonTerminal: boolean;
  readonly events: TraceEventModel[];
  readonly totalEvents: number;
  readonly truncated: boolean;
  readonly groups: TraceGroup[];
  readonly categoryCounts: Readonly<Record<string, number>>;
  readonly activeEvent: TraceEventModel | null;
  readonly selectedEvent: TraceEventModel | null;
  readonly selectedKey: string | null;
  readonly expandedKeys: Record<string, boolean>;
  readonly collapsedGroups: Record<string, boolean>;
  readonly errors: TraceErrorModel[];
  readonly metrics: TraceMetricModel[];
  readonly correlationId: string | null;
  readonly error: TraceErrorView | null;
  readonly busy: boolean;
  readonly refreshing: boolean;
  readonly canRefresh: boolean;
  readonly polling: Readonly<{
    active: boolean;
    attempts: number;
    maxAttempts: number;
    intervalMs: number;
    exhausted: boolean;
  }>;
  readonly lastUpdatedAt: string | null;
  readonly config: TraceConfig;
}

export interface TraceController {
  load(executionId: string | null): Promise<TraceState>;
  refresh(): Promise<TraceState>;
  select(key: string): TraceState;
  toggleEvent(key: string): TraceState;
  toggleGroup(groupId: string): TraceState;
  expandAll(): TraceState;
  collapseAll(): TraceState;
  stop(): TraceState;
  dispose(): TraceState;
  getState(): TraceState;
}

export interface CreateTraceControllerOptions {
  config?: TraceConfigInput;
  apiClient?: {
    getExecutionTrace(
      executionId: string,
      options?: { signal?: AbortSignal },
    ): Promise<unknown>;
  } | null;
  auth?: { hasScope(scope: string): boolean } | null;
  onChange?: (state: TraceState) => void;
  setTimeout?: typeof setTimeout;
  clearTimeout?: typeof clearTimeout;
  AbortController?: typeof AbortController;
}

export declare const TRACE_STAGES: ReadonlyArray<{
  id: string;
  label: string;
}>;
export declare function validateConfig(
  raw?: TraceConfigInput,
): TraceConfig;
export declare function normalizeTraceModel(
  raw: unknown,
  requestedId: string,
  maxEvents?: number,
): TraceModel;
export declare function groupEvents(
  events: TraceEventModel[],
): TraceGroup[];
export declare function metadataEntries(
  metadata: Record<string, unknown>,
  limit?: number,
): MetadataEntry[];
export declare function formatTimestamp(
  value: string | null,
  locale?: string,
): string | null;
export declare function formatDuration(
  durationMs: number | null,
): string | null;
export declare function createTraceController(
  options?: CreateTraceControllerOptions,
): TraceController;
