const BASE_URL = import.meta.env.VITE_API_BASE_URL || ''

async function request(path, options = {}) {
  const res = await fetch(`${BASE_URL}${path}`, {
    headers: {
      'Content-Type': 'application/json',
      ...(options.headers || {}),
    },
    ...options,
  })
  if (!res.ok) {
    let detail = `HTTP ${res.status}`
    try {
      const data = await res.json()
      detail = typeof data.detail === 'string' ? data.detail : JSON.stringify(data.detail || data)
    } catch {
      // keep default detail
    }
    const err = new Error(detail)
    err.status = res.status
    throw err
  }
  return res.json()
}

export const api = {
  health: () => request('/api/health'),
  listSchemes: (language = 'en', category = '', state = '') => {
    const params = new URLSearchParams({ language })
    if (category) params.set('category', category)
    if (state) params.set('state', state)
    return request(`/api/schemes?${params.toString()}`)
  },
  getScheme: (id, language = 'en') => request(`/api/schemes/${id}?language=${language}`),
  searchSchemes: (query, language = 'en', top_k = 6, category = null, state = null) =>
    request('/api/search', {
      method: 'POST',
      body: JSON.stringify({ query, language, top_k, category, state }),
    }),
  screenEligibility: (profile, language = 'en') =>
    request('/api/eligibility', {
      method: 'POST',
      body: JSON.stringify({ profile, language }),
    }),
  startCall: (language = 'hi', caller_number = '+91-SIMULATOR') =>
    request('/api/call/start', {
      method: 'POST',
      body: JSON.stringify({ language, caller_number, channel: 'simulator' }),
    }),
  sendCallTurn: (session_id, user_text, dtmf_digit = null, language = null) =>
    request('/api/call/turn', {
      method: 'POST',
      body: JSON.stringify({ session_id, user_text, dtmf_digit, language }),
    }),
  triggerExotelOutbound: (to_number, language = 'hi') =>
    request('/api/exotel/outbound', {
      method: 'POST',
      body: JSON.stringify({ to_number, language }),
    }),
  bhashiniTTS: (text, language = 'hi') =>
    request('/api/voice/tts', {
      method: 'POST',
      body: JSON.stringify({ text, language }),
    }),
}
