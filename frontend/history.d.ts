export interface HistoryConfig {
  historyPageSize?: number;
  historySummaryMaxLength?: number;
  historySupportsDateFilter?: boolean;
  historySupportsQuerySearch?: boolean;
}
export interface HistoryCriteria {
  page: number; pageSize: number; status: string; executionId: string;
  query: string; dateFrom: string; dateTo: string;
  sort: string; order: "asc" | "desc";
}
export interface HistoryItem {
  executionId: string; status: string | null; statusLabel: string;
  createdAt: string | null; startedAt: string | null;
  finishedAt: string | null; durationMs: number | null;
  correlationId: string | null; querySummary: string | null;
  querySummaryTruncated: boolean; resultSummary: string | null;
  resultSummaryTruncated: boolean;
  links: Record<"execution" | "trace" | "memory" | "knowledge" |
    "learning" | "evolution", string>;
}
export interface HistoryState {
  viewState: string; items: HistoryItem[]; criteria: HistoryCriteria;
  error: { key: string; message: string } | null; busy: boolean;
  refreshing: boolean; supportsDateFilter: boolean;
  supportsQuerySearch: boolean; lastUpdatedAt: string | null;
}
export interface HistoryController {
  getState(): HistoryState;
  load(criteria?: Partial<HistoryCriteria>): Promise<HistoryState>;
  refresh(): Promise<HistoryState>;
  applyFilters(filters: Partial<HistoryCriteria>): Promise<HistoryState>;
  setPage(page: number): Promise<HistoryState>;
  nextPage(): Promise<HistoryState>;
  previousPage(): Promise<HistoryState>;
  setPageSize(pageSize: number): Promise<HistoryState>;
  setSort(sort: string, order: string): Promise<HistoryState>;
  stop(): void;
}
export declare function createHistoryController(options: {
  config?: HistoryConfig; apiClient?: unknown; auth?: unknown;
  onChange?: (state: HistoryState) => void;
}): HistoryController;
