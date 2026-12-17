export function getApiBase() {
  if (typeof window === 'undefined') return process.env.NEXT_PUBLIC_API_BASE || '';
  const saved = window.localStorage?.getItem('sutra_server_url') || '';
  return saved ? saved.replace(/\/+$/, '') : (process.env.NEXT_PUBLIC_API_BASE || '');
}

export function setApiBase(url) {
  if (typeof window !== 'undefined' && window.localStorage) {
    const clean = (url || '').trim().replace(/\/+$/, '');
    if (clean) window.localStorage.setItem('sutra_server_url', clean);
    else window.localStorage.removeItem('sutra_server_url');
  }
}

async function req(path, options = {}) {
  try {
    const base = getApiBase();
    const res = await fetch(`${base}${path}`, {
      headers: { 'Content-Type': 'application/json', ...(options.headers || {}) },
      ...options,
    });
    const text = await res.text();
    if (!text) return { statusCode: res.status, ok: false, data: {} };
    const data = JSON.parse(text);
    return { statusCode: res.status, ok: res.ok && !!data && typeof data === 'object', data };
  } catch {
    return { statusCode: 0, ok: false, data: {} };
  }
}

export const api = {
  health: () => req('/api/health'),
  chat: (payload) => req('/api/chat', { method: 'POST', body: JSON.stringify(payload) }),
  chatSessions: () => req('/api/chat/sessions'),
  createChatSession: (payload) => req('/api/chat/sessions', { method: 'POST', body: JSON.stringify(payload) }),
  getChatSession: (id) => req(`/api/chat/sessions/${encodeURIComponent(id)}`),
  deleteChatSession: (id) => req(`/api/chat/sessions/${encodeURIComponent(id)}`, { method: 'DELETE' }),
  vault: () => req('/api/vault'),
  exportVault: () => req('/api/vault/export'),
  restoreVault: (payload) => req('/api/vault/restore', { method: 'POST', body: JSON.stringify(payload) }),
  upsertFact: (payload) => req('/api/vault/fact', { method: 'POST', body: JSON.stringify(payload) }),
  splitUpdate: (payload) => req('/api/vault/split-update', { method: 'POST', body: JSON.stringify(payload) }),
  rollback: (steps = 1) => req('/api/vault/rollback', { method: 'POST', body: JSON.stringify({ steps }) }),
  mediaList: () => req('/api/media'),
  uploadImage: (payload) => req('/api/media/image', { method: 'POST', body: JSON.stringify(payload) }),
  uploadVideo: (payload) => req('/api/media/video', { method: 'POST', body: JSON.stringify(payload) }),
  matchMedia: (payload) => req('/api/media/match', { method: 'POST', body: JSON.stringify(payload) }),
  workers: () => req('/api/workers'),
  controlWorkers: (payload) => req('/api/workers/control', { method: 'POST', body: JSON.stringify(payload) }),
  eveningReports: () => req('/api/reports/evening'),
  generateEveningReport: () => req('/api/reports/evening/generate', { method: 'POST', body: JSON.stringify({}) }),
  models3d: () => req('/api/models3d'),
  generate3d: (payload) => req('/api/models3d/generate', { method: 'POST', body: JSON.stringify(payload) }),
  tiers: () => req('/api/tiers'),
  setTier: (tier) => req('/api/tiers', { method: 'POST', body: JSON.stringify({ tier }) }),
};
