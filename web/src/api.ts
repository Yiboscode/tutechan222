const BASE = '/mall-api';
let csrfToken = '';
export class ApiError extends Error {
  constructor(public code: string, message: string, public status: number) { super(message); this.name = 'ApiError'; }
}
export function setCsrf(value: string) { csrfToken = value || ''; }
async function request<T = any>(method: string, path: string, body?: unknown): Promise<T> {
  const form = body instanceof FormData;
  const headers: Record<string, string> = { Accept: 'application/json' };
  if (body !== undefined && !form) headers['Content-Type'] = 'application/json';
  if (!['GET', 'HEAD', 'OPTIONS'].includes(method) && csrfToken) headers['X-CSRF-Token'] = csrfToken;
  const controller = new AbortController();
  const timer = setTimeout(() => controller.abort(), form ? 180000 : 30000);
  let response: Response;
  try {
    response = await fetch(BASE + path, { method, credentials: 'include', headers, body: body === undefined ? undefined : form ? body : JSON.stringify(body), signal: controller.signal });
  } catch (e) {
    throw new ApiError('NETWORK', e instanceof Error && e.name === 'AbortError' ? '请求超时，请稍后重试' : '暂时无法连接服务，请检查网络', 0);
  } finally { clearTimeout(timer); }
  const payload = await response.json().catch(() => ({}));
  if (!response.ok) {
    const detail = payload.error || payload.detail || {};
    const message = Array.isArray(detail) ? detail.map((x: any) => `${(x.loc || []).slice(1).join('.')} ${x.msg}`).join('；') : detail.message || payload.message || '请求未完成';
    if (response.status === 401 && !path.startsWith('/auth/login') && !path.startsWith('/auth/me')) window.dispatchEvent(new Event('mall-auth-expired'));
    throw new ApiError(detail.code || 'REQUEST_FAILED', message, response.status);
  }
  const data = payload.data === undefined ? payload : payload.data;
  if (data?.csrf_token) setCsrf(data.csrf_token);
  return data as T;
}
export const api = {
  get: <T = any>(path: string) => request<T>('GET', path),
  post: <T = any>(path: string, body?: unknown) => request<T>('POST', path, body),
  patch: <T = any>(path: string, body?: unknown) => request<T>('PATCH', path, body),
  del: <T = any>(path: string) => request<T>('DELETE', path),
  delete: <T = any>(path: string) => request<T>('DELETE', path),
  put: <T = any>(path: string, body?: unknown) => request<T>('PUT', path, body),
  list: async <T = any>(path: string): Promise<T[]> => { const data = await request<any>('GET', path); return Array.isArray(data) ? data : data.items || []; },
  upload: async (file: File | Blob, kind = 'image') => { const data = new FormData(); data.append('file', file, file instanceof File ? file.name : 'recording.webm'); data.append('kind', kind); return request<any>('POST', '/media', data); },
  download: async (path: string, filename = '报表.csv') => {
    const result = await fetch(BASE + path, { credentials: 'include' });
    if (!result.ok) throw new ApiError('EXPORT_FAILED', '导出失败，请检查权限与查询条件', result.status);
    const url = URL.createObjectURL(await result.blob()); const anchor = document.createElement('a'); anchor.href = url; anchor.download = filename; anchor.click(); setTimeout(() => URL.revokeObjectURL(url), 1000);
  },
};
