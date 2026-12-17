export interface CognitiveDashboardConfig {
  cognitivePollIntervalMs?: number;
  cognitivePollMaxAttempts?: number;
  cognitiveAnswerMaxLength?: number;
  cognitiveSummaryMaxLength?: number;
  cognitiveMaxTransitions?: number;
  cognitiveMaxMetrics?: number;
}
export type CognitiveDashboardViewState =
  | "idle" | "loading" | "running" | "partial" | "completed"
  | "failed" | "unavailable" | "error" | "unknown";
export interface CognitiveStageView {
  id: string; label: string; state: string; stateLabel: string;
  mark: string; startedAt: string | null;
  completedAt: string | null; durationMs: number | null;
}
export interface CognitiveDashboardSnapshot {
  viewState: CognitiveDashboardViewState;
  executionId: string | null;
  summary: Record<string, unknown>;
  sectionErrors: Record<string, unknown>;
  partialSections: string[];
  navigation: Array<{ id: string; label: string; href: string }>;
  error: unknown; busy: boolean; canRefresh: boolean;
  polling: { active: boolean; attempts: number; maxAttempts: number;
             intervalMs: number; exhausted: boolean };
  lastUpdatedAt: string | null;
}
export interface CognitiveDashboardController {
  load(executionId: string | null): Promise<CognitiveDashboardSnapshot>;
  refresh(): Promise<CognitiveDashboardSnapshot>;
  stop(): void; dispose(): void;
  getState(): CognitiveDashboardSnapshot;
}
export declare function createCognitiveDashboardController(options: {
  config?: CognitiveDashboardConfig;
  apiClient?: unknown; auth?: unknown;
  onChange?: (state: CognitiveDashboardSnapshot) => void;
}): CognitiveDashboardController;
