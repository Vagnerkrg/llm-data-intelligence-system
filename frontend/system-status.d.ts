export type SystemStatus = "operational" | "degraded" | "unavailable"
  | "maintenance" | "unknown";
export interface StatusPresentation {
  status: SystemStatus; label: string; mark: string; tone: string;
}
export interface ComponentStatus {
  id: string; label: string; status: SystemStatus;
  statusLabel: string; mark: string; tone: string;
  detail: string | null; lastCheckedAt: string | null;
  latencyMs: number | null; availability: number | null;
}
export interface SystemStatusModel {
  overall: StatusPresentation;
  declaredStatus: string | null;
  app: string | null;
  version: string | null;
  environment: string | null;
  lastCheckedAt: string | null;
  detailsVisible: boolean;
  components: { items: ComponentStatus[]; truncated: boolean;
    total: number } | null;
  metrics: Record<string, number | null> | null;
  incidents: Array<{ title: string; status: SystemStatus;
    statusLabel: string; startedAt: string | null }> | null;
  observability: Array<{ key: string; value: string }> | null;
  partial: boolean;
}
export interface SystemStatusState {
  viewState: "idle" | "loading" | "ready" | "partial"
    | "unavailable" | "error";
  model: SystemStatusModel | null;
  error: { key: string; message: string; status: number | null;
    code: string | null; correlationId: string | null } | null;
  refreshing: boolean;
  lastCheckedAt: string | null;
  autoRefreshAttempts: number;
  autoRefreshActive: boolean;
}
export interface SystemStatusController {
  getState(): SystemStatusState;
  load(options?: { automatic?: boolean }): Promise<SystemStatusState>;
  refresh(): Promise<SystemStatusState>;
  stop(): void;
}
export declare function mapStatus(raw: unknown): SystemStatus;
export declare function present(raw: unknown): StatusPresentation;
export declare function createSystemStatusController(options: {
  config?: Record<string, unknown>;
  apiClient?: { getSystemStatus(): Promise<unknown> };
  auth?: { hasScope(scope: string): boolean };
  onChange?: (state: SystemStatusState) => void;
}): SystemStatusController;
