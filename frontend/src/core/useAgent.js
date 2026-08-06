// 会话 + SSE + 原语状态整合 — 业务方只需提供 agentConfig 即获得完整交互闭环
import { ref, reactive, computed } from 'vue'
import { createApi } from './api.js'
import { readSSEStream } from './sse.js'
import { typeText, waitTypingDone } from './typewriter.js'
import { useSession } from './useSession.js'
import { resolveSpec, EVENT_TYPES } from './registry.js'

export function useAgent(config) {
  const api = createApi(config.base || '/api')
  const { sessionId, initSession, resetSession } = useSession({
    storageKey: config.sessionStorageKey || 'sentry_session_id',
    base: config.base || '/api',
  })

  const messages = ref([])
  const isStreaming = ref(false)
  // 原语 UI 状态
  const ui = reactive({
    showToken: false,
    showConfirm: false,
    showFeedback: false,
    confirmData: null,
    error: null,
    waitingReply: false,
    feedbackShown: false,
  })

  let currentAssistant = null
  const sessionExpiredKeywords = config.sessionExpiredKeywords || ['会话不存在', '会话已结束', '会话已归档']

  // 输入禁用语义：流式进行中 或 弹窗要求用户操作
  const inputDisabled = computed(() => isStreaming.value || ui.showFeedback || ui.showToken || ui.showConfirm)

  function _resetUI() {
    ui.showToken = false
    ui.showConfirm = false
    ui.showFeedback = false
    ui.confirmData = null
    ui.error = null
    ui.waitingReply = false
    ui.feedbackShown = false
  }

  async function _onEvent(data, block) {
    const spec = resolveSpec(config.events, block.event)
    const type = spec?.type
    const text = typeof data === 'string' ? data : data?.message ?? null

    switch (type) {
      case EVENT_TYPES.TEXT:
        if (typeof data === 'string') await typeText(currentAssistant, data)
        break
      case EVENT_TYPES.NOTE:
        if (typeof data === 'string') await typeText(currentAssistant, data)
        break
      case EVENT_TYPES.TOKEN:
        ui.showToken = true
        if (text) await typeText(currentAssistant, text)
        break
      case EVENT_TYPES.CONFIRM:
        ui.confirmData = data
        ui.showConfirm = true
        if (text) await typeText(currentAssistant, text)
        break
      case EVENT_TYPES.FEEDBACK:
        ui.showFeedback = true
        ui.feedbackShown = true
        break
      case EVENT_TYPES.DONE:
        ui.waitingReply = !!(data && data.waiting)
        break
      case EVENT_TYPES.ERROR: {
        ui.error = typeof data === 'string' ? data : '操作失败'
        const expired = sessionExpiredKeywords.some(k => ui.error.includes(k))
        if (expired) {
          await resetSession()
          messages.value = []
          _resetUI()
          messages.value.push({ role: 'assistant', content: '会话已刷新，请重新开始。' })
        } else if (currentAssistant) {
          currentAssistant.content += `[错误] ${ui.error}`
        }
        break
      }
      default:
        // 业务自定义处理
        if (spec?.run) await spec.run({ ui, messages, typeText }, data, block)
        break
    }
  }

  async function _stream(requestFn) {
    isStreaming.value = true
    currentAssistant = reactive({ role: 'assistant', content: '' })
    messages.value.push(currentAssistant)
    try {
      const resp = await requestFn()
      if (!resp.ok) {
        const body = await resp.json().catch(() => null)
        const msg = body?.message || `请求失败 (${resp.status})`
        ui.error = msg
        currentAssistant.content += `[错误] ${msg}`
      } else {
        await readSSEStream(resp, { '*': (d, b) => _onEvent(d, b) })
      }
      await waitTypingDone()
    } catch {
      if (currentAssistant && !currentAssistant.content) {
        currentAssistant.content = '[错误] 网络连接异常，请稍后重试'
      }
    } finally {
      if (currentAssistant && !currentAssistant.content) {
        const idx = messages.value.indexOf(currentAssistant)
        if (idx >= 0) messages.value.splice(idx, 1)
      }
      currentAssistant = null
      isStreaming.value = false
    }
  }

  // 发送消息：中断等待中走 reply resume，否则走 chat
  function sendMessage(text) {
    if (!text || !text.trim() || isStreaming.value) return Promise.resolve()
    const content = String(text).trim()
    messages.value.push({ role: 'user', content })
    if (ui.waitingReply) {
      return _stream(() => api.resume(sessionId.value, 'reply', { reply: content }))
    }
    return _stream(() => api.chat(sessionId.value, content))
  }

  // 中断恢复：confirm/cancel/业务自定义 action
  function resume(action, data = {}) {
    return _stream(() => api.resume(sessionId.value, action, data))
  }

  async function submitFeedback(score, comment = '') {
    await api.submitFeedback(sessionId.value, score, comment)
    ui.showFeedback = false
    ui.feedbackShown = true
  }

  async function init() {
    _resetUI()
    await initSession()
  }

  return { messages, isStreaming, ui, inputDisabled, sessionId, init, sendMessage, resume, submitFeedback, resetSession }
}
