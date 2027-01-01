// @ts-check
// Cliente de la API. El token de acceso vive SOLO en memoria (variable de módulo): nunca en
// localStorage, sessionStorage ni cookies accesibles. El refresh viaja en la cookie HttpOnly del
// mismo origen (cliente «web»: cabecera X-Cupii-Client y comprobación de Origin en el servidor).

import { ERROR_MESSAGES } from './labels.js';

const BASE = '/api/v1';
const CLIENT_HEADER = { 'X-Cupii-Client': 'web' };

/** @type {string | null} */
let accessToken = null;
/** @type {Promise<boolean> | null} */
let refreshing = null;
/** @type {() => void} */
let onAuthLost = () => {};

export class ApiError extends Error {
  /**
   * @param {number} status
   * @param {string | null} code
   * @param {string} detail
   */
  constructor(status, code, detail) {
    super(detail);
    this.status = status;
    this.code = code;
    this.detail = detail;
  }
  /** Mensaje en español para mostrar a la persona. */
  get friendly() {
    const known = this.code ? /** @type {Record<string,string>} */ (ERROR_MESSAGES)[this.code] : undefined;
    if (known) return known;
    if (this.status === 0) return 'No se pudo contactar con el servidor.';
    if (this.status === 404) return 'No encontrado o sin acceso.';
    if (this.status === 429) return ERROR_MESSAGES.rate_limited;
    if (this.status === 403) return ERROR_MESSAGES.admin_forbidden;
    return this.detail || 'Se ha producido un error.';
  }
}

/** @type {() => void} */
let onForbidden = () => {};

/** Se invoca ante un 403 `admin_forbidden` (p. ej. rol revocado): la app comprueba si sigue habiendo acceso. @param {() => void} fn */
export function setForbiddenHandler(fn) {
  onForbidden = fn;
}

/** @type {() => void} */
let onMfaRequired = () => {};

/** Se invoca si la sesión deja de estar verificada (403 `admin_mfa_required`). @param {() => void} fn */
export function setMfaRequiredHandler(fn) {
  onMfaRequired = fn;
}

/** @param {() => void} fn */
export function setAuthLostHandler(fn) {
  onAuthLost = fn;
}

/** @param {Response} res */
async function toError(res) {
  /** @type {any} */
  let body = null;
  try {
    body = await res.json();
  } catch {
    body = null;
  }
  return new ApiError(res.status, body && typeof body.code === 'string' ? body.code : null, (body && body.detail) || res.statusText);
}

/** @param {any} result */
function storeTokens(result) {
  accessToken = result.tokens.accessToken;
}

/**
 * @param {string} email
 * @param {string} password
 */
export async function login(email, password) {
  let res;
  try {
    res = await fetch(`${BASE}/auth/login`, {
      method: 'POST',
      headers: { ...CLIENT_HEADER, 'Content-Type': 'application/json' },
      body: JSON.stringify({ email, password }),
    });
  } catch {
    throw new ApiError(0, null, 'network');
  }
  if (!res.ok) throw await toError(res);
  storeTokens(await res.json());
}

/** Rota la cookie de refresh y obtiene un token de acceso nuevo. Una sola petición a la vez. */
export function refresh() {
  if (!refreshing) {
    refreshing = (async () => {
      try {
        const res = await fetch(`${BASE}/auth/refresh`, { method: 'POST', headers: CLIENT_HEADER });
        if (!res.ok) {
          accessToken = null;
          return false;
        }
        storeTokens(await res.json());
        return true;
      } catch {
        return false;
      } finally {
        refreshing = null;
      }
    })();
  }
  return refreshing;
}

export async function logout() {
  try {
    await fetch(`${BASE}/auth/logout`, {
      method: 'POST',
      headers: { ...CLIENT_HEADER, ...(accessToken ? { Authorization: `Bearer ${accessToken}` } : {}) },
    });
  } catch {
    /* sin red: el token en memoria se descarta igualmente */
  }
  accessToken = null;
}

export const hasToken = () => accessToken !== null;

/**
 * @param {string} method
 * @param {string} path  relativa a /api/v1
 * @param {{query?: Record<string, any>, body?: any, blob?: boolean}} [opts]
 * @returns {Promise<any>}
 */
export async function request(method, path, opts = {}) {
  const url = new URL(`${BASE}${path}`, window.location.origin);
  for (const [k, v] of Object.entries(opts.query || {})) {
    if (v !== undefined && v !== null && v !== '') url.searchParams.set(k, String(v));
  }
  const send = () =>
    fetch(url, {
      method,
      headers: {
        ...(accessToken ? { Authorization: `Bearer ${accessToken}` } : {}),
        ...(opts.body !== undefined ? { 'Content-Type': 'application/json' } : {}),
      },
      body: opts.body !== undefined ? JSON.stringify(opts.body) : undefined,
      cache: 'no-store',
    });
  /** @type {Response} */
  let res;
  try {
    res = await send();
    if (res.status === 401) {
      if (await refresh()) res = await send();
      if (res.status === 401) {
        accessToken = null;
        onAuthLost();
        throw await toError(res);
      }
    }
  } catch (err) {
    if (err instanceof ApiError) throw err;
    throw new ApiError(0, null, 'network');
  }
  if (!res.ok) {
    const err = await toError(res);
    if (err.code === 'admin_forbidden' && path !== '/admin/me') onForbidden();
    if (err.code === 'admin_mfa_required' && path !== '/admin/me') onMfaRequired();
    throw err;
  }
  if (opts.blob) return res.blob();
  if (res.status === 204) return null;
  return res.json();
}

/**
 * @param {string} path
 * @param {Record<string, any>} [query]
 */
export const get = (path, query) => request('GET', path, { query });
export const post = (/** @type {string} */ path, /** @type {any} */ body) => request('POST', path, { body });
