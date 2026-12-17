export interface FlowState {
  view: string; executionId: string | null;
  correlationId: string | null; querySummary: string | null;
  finalAnswer: string | null; lifecycle: string;
  returnTo: string | null; interruption: string | null;
  retryAttempts: number; history: string[];
  links: Record<string, string>;
}
export interface RecoveryDecision {
  action: string; retryable: boolean; message: string;
}
export declare function routeFor(view: string, executionId?: string | null): string;
export declare function parseRoute(hash: string): { view: string; executionId: string | null };
export declare function lifecycleState(status?: string): string;
export declare function shouldPoll(status: string, attempts: number, maxAttempts: number): boolean;
export declare function recoveryDecision(error: unknown, attempts: number, maxAttempts: number): RecoveryDecision;
export declare function createFlowController(options?: {
  maxRetryAttempts?: number; queryContextMaxLength?: number;
}): {
  getState(): FlowState; links(): Record<string, string>;
  startExecution(input: { executionId?: string; correlationId?: string; query?: string }): string;
  enterRoute(view: string, executionId?: string | null): FlowState;
  recoverFromHash(hash: string): FlowState;
  contextFor(view: string): { view: string; executionId: string | null; correlationId: string | null; route: string };
  noteLifecycle(status: string, finalAnswer?: string): FlowState;
  noteInterruption(kind: string, view: string, executionId?: string | null): FlowState;
  resumeAfterLogin(): string;
  recovery(error: unknown): RecoveryDecision;
  resetRetry(): void;
  shouldPoll(status: string, attempts: number, maxAttempts: number): boolean;
};
