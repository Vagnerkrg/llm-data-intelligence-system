export type UiState = "idle" | "loading" | "success" | "empty" |
  "partial" | "unavailable" | "error" | "retry" | "timeout" | "cancelled";
export type ErrorCategory = "validation" | "authentication" |
  "authorization" | "not_found" | "rate_limited" | "server" |
  "network" | "timeout" | "cancelled" | "unavailable" | "contract" |
  "unknown";
export interface ErrorDescriptor {
  category: ErrorCategory; state: UiState; title: string;
  message: string; retryable: boolean; status: number | null;
  correlationId: string | null;
}
export interface RegionSnapshot {
  state: UiState; attempt: number; maxAttempts: number;
  error: ErrorDescriptor | null; hasData: boolean; partial: boolean;
}
export interface StatesConfig {
  uiRetryMaxAttempts?: number; uiRetryBaseDelayMs?: number;
  uiRetryMaxDelayMs?: number;
}
export interface Region {
  getState(): RegionSnapshot;
  subscribe(fn: (s: RegionSnapshot) => void): () => void;
  startLoading(): RegionSnapshot;
  succeed(hasData: boolean): RegionSnapshot;
  markPartial(): RegionSnapshot;
  markUnavailable(error?: unknown): RegionSnapshot;
  fail(error: unknown): RegionSnapshot;
  beginRetry(): number | null;
  canRetry(): boolean;
  cancel(): RegionSnapshot;
  reset(): RegionSnapshot;
}
export declare const UI_STATES: UiState[];
export declare const INTEGRATION_SURFACES: string[];
export declare function mapViewState(viewState: string): UiState;
export declare function validateConfig(raw?: StatesConfig): {
  retryMaxAttempts: number; retryBaseDelayMs: number;
  retryMaxDelayMs: number };
export declare function canTransition(from: UiState, to: UiState): boolean;
export declare function mapError(error: unknown): ErrorDescriptor;
export declare function sanitizeLabel(value: unknown,
  maxLength?: number): string | null;
export declare function createRetryPolicy(options?: {
  maxAttempts?: number; baseDelayMs?: number; maxDelayMs?: number;
}): { maxAttempts: number; baseDelayMs: number; maxDelayMs: number;
  delayFor(attempt: number): number;
  shouldRetry(d: ErrorDescriptor, attempt: number): boolean;
  feedbackFor(attempt: number): string };
export declare function createRegion(options?: {
  retry?: { maxAttempts?: number; baseDelayMs?: number;
    maxDelayMs?: number };
}): Region;
export declare function renderState(snapshot: RegionSnapshot,
  options?: Record<string, unknown>): HTMLElement | null;
export declare function installGlobalErrorBoundary(
  onError: (d: ErrorDescriptor) => void): boolean;
