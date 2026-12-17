export type QueryStatus =
  | "initial" | "empty" | "ready" | "loading" | "processing"
  | "success" | "error" | "timeout" | "cancelled";

export type QueryErrorKey =
  | "validation" | "authentication" | "authorization" | "timeout"
  | "unavailable" | "server" | "network" | "cancelled" | "contract"
  | "unexpected";

export interface QueryConfig {
  queryMaxLength?: number;
  queryRecentLimit?: number;
}

export interface ValidatedQueryConfig {
  readonly maxLength: number;
  readonly recentLimit: number;
}

export interface QueryValidation {
  valid: boolean;
  value: string;
  error: string | null;
}

export interface QueryErrorView {
  readonly key: QueryErrorKey;
  readonly status: number | null;
  readonly message: string;
  readonly correlationId: string | null;
  readonly executionId: string | null;
}

export interface RecentQuery {
  query: string;
  executionId: string | null;
}

export interface QueryState {
  readonly status: QueryStatus;
  readonly query: string;
  readonly validationError: string | null;
  readonly error: QueryErrorView | null;
  readonly executionId: string | null;
  readonly executionStatus: string | null;
  readonly correlationId: string | null;
  readonly recent: RecentQuery[];
  readonly maxLength: number;
  readonly busy: boolean;
}

export interface PipelineStageView {
  id: string;
  label: string;
  state: "done" | "active" | "pending";
}

export interface QueryApiClient {
  ask(
    input: { query: string },
    options?: { signal?: AbortSignal },
  ): Promise<{
    executionId: string;
    status: string;
    correlationId?: string | null;
    meta?: { correlationId?: string | null };
  }>;
}

export interface QueryAuth {
  hasScope?(scope: string): boolean;
  setContext?(context: {
    correlationId?: string | null;
    executionId?: string | null;
  }): unknown;
}

export interface QueryController {
  getState(): QueryState;
  setQuery(text: string): QueryState;
  canSubmit(): boolean;
  submit(): Promise<QueryState>;
  cancel(): QueryState;
  clearRecent(): QueryState;
  reset(): QueryState;
  readonly config: ValidatedQueryConfig;
}

export declare const QUERY_STATUSES: readonly QueryStatus[];
export declare const QUERY_EXAMPLES: readonly string[];
export declare const PIPELINE_STAGES: readonly {
  id: string; label: string;
}[];
export declare const ERROR_MESSAGES: Readonly<
  Record<QueryErrorKey, string>>;
export declare const DEFAULT_MAX_LENGTH: number;
export declare function validateConfig(
  raw?: QueryConfig): ValidatedQueryConfig;
export declare function validateQuery(
  input: unknown, config?: ValidatedQueryConfig): QueryValidation;
export declare function mapError(error: unknown): QueryErrorView;
export declare function pipelineState(
  executionStatus: string | null): PipelineStageView[];
export declare function createQueryController(options?: {
  config?: QueryConfig;
  apiClient?: QueryApiClient | null;
  auth?: QueryAuth | null;
  onChange?: (state: QueryState) => void;
  AbortController?: typeof AbortController;
}): QueryController;
