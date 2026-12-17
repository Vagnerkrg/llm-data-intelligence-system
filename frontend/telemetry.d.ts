/* UI Performance & Telemetry types — issue #115. Events carry only
 * allowlisted measurement fields; content fields do not exist here. */
export type TelemetryEventType =
  | "app_startup" | "page_load" | "route_transition" | "api_request"
  | "query_submission" | "view_loading" | "ui_error" | "retry"
  | "resource" | "web_vital";

export interface TelemetryConfig {
  enabled?: boolean;
  environment?: "development" | "testing" | "staging" | "production";
  sampleRate?: number;
  batchSize?: number;
  maxQueue?: number;
  thresholds?: {
    slowRequestMs?: number;
    slowPageMs?: number;
    startupMs?: number;
  };
}

export interface TelemetryEvent {
  type: TelemetryEventType;
  environment: string;
  timestamp: number;
  name?: string;
  durationMs?: number;
  value?: number;
  route?: string;
  fromRoute?: string;
  method?: string;
  path?: string;
  operation?: string;
  status?: number;
  errorKind?: string;
  correlationId?: string;
  executionId?: string;
  slow?: boolean;
  count?: number;
}

export interface TelemetryDiagnostics {
  enabled: boolean;
  environment: string;
  sampleRate: number;
  transportConfigured: boolean;
  queueLength: number;
  thresholds: { slowRequestMs: number; slowPageMs: number;
    startupMs: number };
  counters: Record<string, number>;
  rates: {
    errorRate: number | null;
    retryRate: number | null;
    timeoutRate: number | null;
    cancelledRate: number | null;
  };
}

export interface Telemetry {
  readonly config: Required<TelemetryConfig>;
  record(input: Partial<TelemetryEvent> & { type: TelemetryEventType }):
    boolean;
  recordDuration(type: TelemetryEventType, name: string,
    durationMs: number, extra?: Partial<TelemetryEvent>): boolean;
  startTimer(): (type: TelemetryEventType, name: string,
    extra?: Partial<TelemetryEvent>) => boolean;
  apiHooks(): {
    onRequestStart(event: unknown): void;
    onRequestEnd(event: unknown): void;
  };
  recordRetry(extra?: Partial<TelemetryEvent>): boolean;
  recordUiError(category: string,
    extra?: Partial<TelemetryEvent>): boolean;
  measureStartup(performanceApi?: unknown): boolean;
  collectResources(performanceApi?: unknown): boolean;
  collectWebVitals(performanceApi?: unknown): boolean;
  observeWebVitals(observerCtor?: unknown): unknown;
  diagnostics(): TelemetryDiagnostics;
  flush(): Promise<boolean>;
  peekQueue(): TelemetryEvent[];
  setEnabled(enabled: boolean): boolean;
}

export declare function validateConfig(
  raw?: TelemetryConfig): Required<TelemetryConfig>;
export declare function sanitizeEvent(
  input: unknown, config: Required<TelemetryConfig>,
  timestamp: number): TelemetryEvent | null;
export declare function normalizePath(path: unknown): string | null;
export declare function operationFor(
  method: string, path: string): string;
export declare function createTelemetry(options?: {
  config?: TelemetryConfig;
  transport?: ((batch: TelemetryEvent[]) => unknown) | null;
  now?: () => number;
  random?: () => number;
}): Telemetry;
