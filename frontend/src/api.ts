export type J = Record<string, any>;

async function req<T = any>(method: string, path: string, body?: unknown): Promise<T> {
  const r = await fetch(path, { method, headers: body ? { "Content-Type": "application/json" } : {}, body: body ? JSON.stringify(body) : undefined });
  const d = await r.json().catch(() => ({}));
  if (!r.ok) throw new Error(d.detail || `Request failed (${r.status})`);
  return d as T;
}
export const api = {
  get: <T = any>(p: string) => req<T>("GET", p),
  post: <T = any>(p: string, b: unknown = {}) => req<T>("POST", p, b),
  patch: <T = any>(p: string, b: unknown) => req<T>("PATCH", p, b),
};

export const ROUTE_TEXT_DARK = new Set(["N", "Q", "R", "W"]);
