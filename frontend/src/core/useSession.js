// 会话生命周期 — storage key 参数化，可多个 agent 并行复用
import { ref } from 'vue'

export function useSession({ storageKey = 'sentry_session_id', base = '/api' } = {}) {
  const sessionId = ref(null)

  async function _stateOk(saved) {
    const res = await fetch(`${base}/session/${saved}/state`)
    const data = await res.json()
    return data.code === 0 && data.data?.status === 'active'
  }

  async function _createNew() {
    const res = await fetch(`${base}/session`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: '{}',
    })
    const data = await res.json()
    sessionId.value = data.data.session_id
    localStorage.setItem(storageKey, data.data.session_id)
  }

  async function initSession() {
    const saved = localStorage.getItem(storageKey)
    if (saved) {
      try {
        if (await _stateOk(saved)) {
          sessionId.value = saved
          return
        }
      } catch {
        // 网络异常，保守复用旧 ID
        sessionId.value = saved
        return
      }
      localStorage.removeItem(storageKey)
    }
    await _createNew()
  }

  async function resetSession() {
    localStorage.removeItem(storageKey)
    await _createNew()
  }

  return { sessionId, initSession, resetSession }
}
