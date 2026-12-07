export interface AuthUser {
  user_id: string
  name: string
  role: string
  org_id: string
  branch_id: string | null
}

const TOKEN_KEY = 'bivault_token'
const USER_KEY  = 'bivault_user'

export function getToken(): string | null {
  return localStorage.getItem(TOKEN_KEY)
}

export function getUser(): AuthUser | null {
  const raw = localStorage.getItem(USER_KEY)
  if (!raw) return null
  try { return JSON.parse(raw) as AuthUser } catch { return null }
}

export function saveAuth(token: string, user: AuthUser): void {
  localStorage.setItem(TOKEN_KEY, token)
  localStorage.setItem(USER_KEY, JSON.stringify(user))
}

export function clearAuth(): void {
  localStorage.removeItem(TOKEN_KEY)
  localStorage.removeItem(USER_KEY)
}

export function canWrite(role: string): boolean {
  return ['owner', 'accountant', 'stock_manager'].includes(role)
}

export function canDelete(role: string): boolean {
  return ['owner', 'accountant'].includes(role)
}

export function seeCostPrice(role: string): boolean {
  return ['owner', 'accountant'].includes(role)
}
