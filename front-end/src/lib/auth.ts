"use client";

export interface AuthUser {
  id: string;
  email: string;
  full_name: string;
  phone?: string | null;
  role: "SUPER_ADMIN" | "FOUNDER" | "ACCOUNTANT" | "TECHNICIAN" | "EMPLOYEE" | "CUSTOMER" | string;
  is_active?: boolean;
}

const TOKEN_KEY = "visioncraft_token";
const USER_KEY = "visioncraft_user";

export function getStoredToken(): string | null {
  if (typeof window === "undefined") return null;
  return localStorage.getItem(TOKEN_KEY) || localStorage.getItem("token") || null;
}

export function getStoredUser(): AuthUser | null {
  if (typeof window === "undefined") return null;
  const raw = localStorage.getItem(USER_KEY);
  if (!raw) return null;
  try {
    return JSON.parse(raw);
  } catch {
    return null;
  }
}

export function setAuthSession(token: string, user: AuthUser): void {
  if (typeof window === "undefined") return;
  localStorage.setItem(TOKEN_KEY, token);
  localStorage.setItem("token", token); // for backwards-compatibility
  localStorage.setItem(USER_KEY, JSON.stringify(user));
}

export function clearAuthSession(): void {
  if (typeof window === "undefined") return;
  localStorage.removeItem(TOKEN_KEY);
  localStorage.removeItem("token");
  localStorage.removeItem(USER_KEY);
}

export function isFounder(user: AuthUser | null): boolean {
  if (!user) return false;
  return ["FOUNDER", "SUPER_ADMIN"].includes(user.role);
}

export function isCustomer(user: AuthUser | null): boolean {
  if (!user) return false;
  return user.role === "CUSTOMER";
}

export async function fetchWithAuth(url: string, options: RequestInit = {}): Promise<Response> {
  const token = getStoredToken();
  const headers = new Headers(options.headers || {});
  if (token && !headers.has("Authorization")) {
    headers.set("Authorization", `Bearer ${token}`);
  }
  const response = await fetch(url, { ...options, headers });
  if (response.status === 401) {
    clearAuthSession();
  }
  return response;
}

