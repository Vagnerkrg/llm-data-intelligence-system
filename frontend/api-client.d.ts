export type ExecutionStatus =
  | "pending" | "running" | "completed" | "failed" | "cancelled";
export type ApiErrorKind =
  | "validation" | "authentication" | "authorization" | "not_found"
  | "conflict" | "rate_limit" | "timeout" | "infrastructure" | "network"
  | "cancelled" | "contract" | "unexpected";

export interface ApiClientConfig {
  baseUrl?: string;
  apiBaseUrl?: string;
  healthUrl?: string;
  apiVersion?: string;
  timeoutMs?: number;
  retry?: { maxAttempts?: number; baseDelayMs?: number; maxDelayMs?: number };
  executionsListPath?: string | null;
}

export interface AuthState {
  authenticated?: boolean;
  scopes?: string[];
  canRead?: boolean;
  canExecute?: boolean;
}

export interface AuthProvider {
  getAuthHeaders?: () => Record<string, string> |
    Promise<Record<string, string>>;
  getHeaders?: () => Record<string, string> |
    Promise<Record<string, string>>;
  getAuthState?: () => AuthState | null;
  getState?: () => AuthState | null;
  onAuthenticationError?: (error: ApiErrorModel) => void;
  onAuthorizationError?: (error: ApiErrorModel) => void;
}

export interface TransportRequest {
  method: string;
  url: string;
  path: string;
  headers: Record<string, string>;
  body: unknown;
  correlationId: string;
  executionId: string | null;
  signal: AbortSignal | null;
}

export interface TransportResponse {
  status: number;
  headers?: Record<string, string> | Headers;
  body?: string | object | null;
  data?: string | object | null;
}

export type HttpTransport = (
  request: TransportRequest,
) => Promise<TransportResponse>;

export interface CallOptions {
  correlationId?: string;
  timeoutMs?: number;
  signal?: AbortSignal;
}

export interface ResponseMeta {
  status: number;
  correlationId: string | null;
  executionId: string | null;
  attempts: number;
  headers: Record<string, string>;
}

export interface ApiErrorModel {
  name: "ApiClientError";
  kind: ApiErrorKind;
  code: string;
  status: number | null;
  message: string;
  correlationId: string | null;
  executionId: string | null;
  details: unknown;
  retryable: boolean;
  attempts: number;
}

export declare class ApiClientError extends Error implements ApiErrorModel {
  kind: ApiErrorKind;
  code: string;
  status: number | null;
  correlationId: string | null;
  executionId: string | null;
  details: unknown;
  retryable: boolean;
  attempts: number;
  toJSON(): ApiErrorModel;
}

export interface ExecutionModel {
  executionId: string;
  status: ExecutionStatus;
  createdAt: string | null;
  startedAt: string | null;
  finishedAt: string | null;
  durationMs: number | null;
  correlationId: string | null;
  metadata: Record<string, unknown>;
  result: {
    answer: string | null;
    data: Record<string, unknown>;
    metadata: Record<string, unknown>;
  } | null;
  error: {
    code: string;
    message: string;
    details: Record<string, unknown>;
  } | null;
  meta: ResponseMeta;
}

export interface ExecutionListModel {
  items: ExecutionModel[];
  total: number;
  metadata: Record<string, unknown>;
  meta: ResponseMeta;
}

export interface ExecutionTraceModel {
  executionId: string;
  status: ExecutionStatus;
  startedAt: string | null;
  finishedAt: string | null;
  durationMs: number | null;
  state: unknown;
  events: Array<Record<string, unknown>>;
  metrics: Array<Record<string, unknown>>;
  errors: Array<Record<string, unknown>>;
  meta: ResponseMeta;
}

export interface CognitiveStageModel {
  status: string;
  component: string | null;
  stage: string;
  startedAt: string | null;
  completedAt: string | null;
  durationMs: number | null;
  result: Record<string, unknown>;
  metadata: Record<string, unknown>;
}

export interface CognitiveStateModel {
  executionId: string;
  executionStatus: ExecutionStatus;
  stages: Record<string, CognitiveStageModel>;
  meta: ResponseMeta;
}

export interface MemoryModel {
  executionId: string;
  items: Array<Record<string, unknown>>;
  total: number;
  metadata: Record<string, unknown>;
  meta: ResponseMeta;
}

export interface KnowledgeModel extends MemoryModel {}
export interface LearningModel {
  executionId: string;
  signals: Array<Record<string, unknown>>;
  outcomes: Array<Record<string, unknown>>;
  metadata: Record<string, unknown>;
  meta: ResponseMeta;
}
export interface EvolutionModel {
  executionId: string;
  decisions: Array<Record<string, unknown>>;
  adaptations: Array<Record<string, unknown>>;
  metadata: Record<string, unknown>;
  meta: ResponseMeta;
}
export interface SystemStatusModel {
  status: string;
  app: string | null;
  version: string | null;
  environment: string | null;
  meta: ResponseMeta;
}

export interface AskInput {
  query: string;
  context?: Record<string, unknown>;
  options?: {
    timeout_ms?: number;
    metadata?: Record<string, unknown>;
  };
}

export interface ApiClient {
  readonly config: Readonly<Required<ApiClientConfig>>;
  readonly endpoints: Readonly<Record<string, unknown>>;
  getPendingCount(): number;
  ask(input: string | AskInput, options?: CallOptions):
    Promise<ExecutionModel>;
  getExecutions(query?: Record<string, unknown>, options?: CallOptions):
    Promise<ExecutionListModel>;
  getExecution(executionId: string, options?: CallOptions):
    Promise<ExecutionModel>;
  getExecutionTrace(executionId: string, options?: CallOptions):
    Promise<ExecutionTraceModel>;
  getCognitiveState(executionId: string, options?: CallOptions):
    Promise<CognitiveStateModel>;
  getMemory(executionId: string, options?: CallOptions):
    Promise<MemoryModel>;
  getKnowledge(executionId: string, options?: CallOptions):
    Promise<KnowledgeModel>;
  getLearning(executionId: string, options?: CallOptions):
    Promise<LearningModel>;
  getEvolution(executionId: string, options?: CallOptions):
    Promise<EvolutionModel>;
  getSystemStatus(options?: CallOptions): Promise<SystemStatusModel>;
}

export interface CreateApiClientOptions extends ApiClientConfig {
  config?: ApiClientConfig;
  transport?: HttpTransport;
  fetch?: typeof fetch;
  authProvider?: AuthProvider |
    (() => Record<string, string> | Promise<Record<string, string>>);
  hooks?: Record<string, (payload: unknown) => void>;
  sleep?: (ms: number) => Promise<void>;
}

export declare function createApiClient(
  options?: CreateApiClientOptions,
): ApiClient;
export declare function createFetchTransport(
  fetchImpl?: typeof fetch,
): HttpTransport;
export declare function validateConfig(
  raw?: ApiClientConfig,
): Readonly<Required<ApiClientConfig>>;
