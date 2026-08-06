// 通用 API 封装 — 所有端点 base 可配（vite proxy 或绝对地址）
export function createApi(base = '/api') {
  async function _json(url, options = {}) {
    const res = await fetch(`${base}${url}`, {
      ...options,
      headers: { 'Content-Type': 'application/json', ...(options.headers || {}) },
    })
    return res.json()
  }

  return {
    // 创建会话 → { code, message, data: { session_id, status } }
    createSession() {
      return _json('/session', { method: 'POST', body: '{}' })
    },
    // 发送消息 → SSE 流 Response
    chat(sessionId, message) {
      return fetch(`${base}/chat/${sessionId}`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ message }),
      })
    },
    // 中断恢复 → SSE 流 Response（action: confirm / cancel / reply / 业务自定义）
    resume(sessionId, action, data = {}) {
      return fetch(`${base}/chat/${sessionId}/resume`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ action, data }),
      })
    },
    // 提交反馈（非 SSE）
    submitFeedback(sessionId, score, comment = '') {
      return _json(`/feedback/${sessionId}`, {
        method: 'POST',
        body: JSON.stringify({ score, comment }),
      })
    },
    // 查询会话状态
    getSessionState(sessionId) {
      return _json(`/session/${sessionId}/state`)
    },
  }
}
