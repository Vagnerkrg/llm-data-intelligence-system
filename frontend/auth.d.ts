/* Authentication & Authorization UI types — issue #104.
   Mirrors frontend/auth.js. No credential type exists here on
   purpose: secrets never become part of UI state. */

export type AuthMode = "session" | "api-key" | "oidc";

export type AuthStatus =
  | "unknown" | "initializing" | "unauthenticated" | "authenticating"
  | "authenticated" | "expired" | "logging-out" | "error";

export interface AuthConfig {
  mode?: AuthMode;
}

export interface UserIdentity {
  id: string | null;
  displayName: string | null;
  email: string | null;
  roles: string[];
}

export interface SessionModel {
  identity: UserIdentity | null;
  scopes: string[];
  expiresAt: number | null;
}

export interface AuthenticationState {
  status: AuthStatus;
  authenticated: boolean;
  identity: UserIdentity | null;
  scopes: string[];
  expiresAt: number | null;
  error: string | null;
  returnRoute: string | null;
  correlationId: string | null;
  executionId: string | null;
  mode: AuthMode;
}

export interface AuthProvider {
  restore?: () => Promise<unknown>;
  login?: (input: Record<string, unknown>) => Promise<unknown>;
  logout?: () => Promise<unknown>;
}

export interface RouteGuardResult {
  allowed: boolean;
  redirect: "login" | "forbidden" | null;
  reason: "public" | "authorized" | "unauthenticated" | "expired"
    | "forbidden";
}

export interface AuthManager {
  getState(): AuthenticationState;
  subscribe(listener: (state: AuthenticationState) => void): () => void;
  restore(): Promise<AuthenticationState>;
  login(input?: Record<string, unknown>): Promise<AuthenticationState>;
  logout(): Promise<AuthenticationState>;
  hasScope(scope: string): boolean;
  guardRoute(routeName: string): RouteGuardResult;
  visibleRoutes(): string[];
  consumeReturnRoute(fallback?: string): string;
  handleApiError(error: unknown):
    { action: "login" | "forbidden"; reason: string } | null;
  checkExpiration(): boolean;
  setContext(context: {
    correlationId?: string | null;
    executionId?: string | null;
  }): AuthenticationState;
  getAuthState(): { authenticated: boolean; scopes: string[] };
  getAuthHeaders(): Record<string, string>;
  onAuthenticationError(error?: unknown): void;
  onAuthorizationError(error?: unknown): void;
}

export declare const AUTH_MODES: AuthMode[];
export declare const AUTH_STATUSES: AuthStatus[];
export declare const ROUTE_SCOPES: Readonly<Record<string, string>>;
export declare function validateConfig(
  raw?: Record<string, unknown>): Readonly<{ mode: AuthMode }>;
export declare function normalizeIdentity(
  raw: unknown): UserIdentity | null;
export declare function normalizeSession(
  raw: unknown): SessionModel | null;
export declare function createAuthManager(options?: {
  config?: AuthConfig;
  provider?: AuthProvider;
  now?: () => number;
  onChange?: (state: AuthenticationState) => void;
}): AuthManager;
