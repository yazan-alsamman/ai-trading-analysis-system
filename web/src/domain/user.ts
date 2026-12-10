/** Actors from the project description. The server enforces every permission;
 *  the rules below only keep the UI from offering what the server would refuse. */
export type UserRole = 'trader' | 'analyst' | 'expert' | 'admin';

export const ROLE_LABELS: Record<UserRole, string> = {
  trader: 'Trader',
  analyst: 'Analyst',
  expert: 'Expert',
  admin: 'Admin',
};

/** Backend `custom_strategy_service.PUBLISH_ROLES`: who may make a strategy public. */
const STRATEGY_PUBLISH_ROLES: readonly string[] = ['analyst', 'expert', 'admin'];

export const canPublishStrategy = (role: string | null | undefined): boolean => STRATEGY_PUBLISH_ROLES.includes(role ?? '');

/**
 * Backend `social.service._check_visibility`: a subscribers-only post must be
 * written by an expert (admins are refused too). On edit the server checks the
 * post's author, not the editor.
 */
export const canPostToSubscribers = (role: string | null | undefined): boolean => role === 'expert';

/** Backend `experts.service`: profile, plans and earnings belong to the expert role only. */
export const hasExpertStudio = (role: string | null | undefined): boolean => role === 'expert';

export interface User {
  id: string;
  name: string;
  email: string;
  role: UserRole;
}

export interface Session {
  user: User;
  /** Bearer (access) token issued by the backend. Absent for demo sessions. */
  token?: string;
  /** Refresh token — sent to /auth/logout so the server can revoke it. */
  refreshToken?: string;
  /** Access-token expiry (epoch ms). */
  expiresAt?: number;
  /** True for the local demo session — nothing was verified by a server. */
  isDemo: boolean;
}

export interface LoginInput {
  email: string;
  password: string;
}

export interface RegisterInput {
  name: string;
  email: string;
  password: string;
}
