import axios from 'axios';

const api = axios.create({timeout: 40000, baseURL: import.meta.env.VITE_API_BASE_URL ?? 'http://localhost:8000'});
let refreshing = null;
export function clearSession() {
  for (const key of ['access_token', 'refresh_token']) localStorage.removeItem(key);
  for (const key of ['vv_kpi', 'vv_chart']) sessionStorage.removeItem(key);
}
export async function refreshAccess() {
  const refresh = localStorage.getItem('refresh_token');
  if (!refresh) throw new Error('Please sign in again.');
  if (!refreshing) refreshing = axios.post(`${api.defaults.baseURL}/api/auth/refresh`, {refresh_token: refresh}, {timeout: 10000})
    .then(({data}) => {
      if (localStorage.getItem('refresh_token') !== refresh) throw new Error('Session changed');
      localStorage.setItem('access_token', data.access_token);
      localStorage.setItem('refresh_token', data.refresh_token);
      return data.access_token;
    }).finally(() => { refreshing = null; });
  return refreshing;
}
api.interceptors.request.use(config => {
  const token = localStorage.getItem('access_token');
  if (token) config.headers.Authorization = `Bearer ${token}`;
  else delete config.headers.Authorization;
  return config;
});
api.interceptors.response.use(response => response, async error => {
  const req = error.config;
  if (error.response?.status === 401 && req && !req._retry && !req.url.startsWith('/api/auth/')) {
    req._retry = true;
    const current = localStorage.getItem('access_token');
    try {
      if (!current || req.headers.Authorization === `Bearer ${current}`) await refreshAccess();
      return api(req);
    } catch (e) {
      if (!e.response || e.response.status === 401) { clearSession(); window.location.replace('/login'); }
      throw e;
    }
  }
  throw error;
});
export function errorText(error, fallback) {
  const detail = error.response?.data?.detail;
  return typeof detail === 'string' ? detail : Array.isArray(detail) ? detail.map(d => d.msg).join('; ') : fallback;
}
export default api;
