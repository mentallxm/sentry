// 事件→原语配置解析 — 替代硬编码 switch。
//
// agentConfig.events 声明每个 SSE 事件应触发的通用原语：
//   text      → 追加到当前助手气泡（打字机）
//   token     → 弹出令牌门 TokenGate
//   confirm   → 弹出确认框 ConfirmDialog
//   feedback  → 弹出反馈弹窗 FeedbackDialog
//   done      → 更新 waitingReply（决定下次发送走 resume 还是 chat）
//   error     → 记录错误 + 会话失效检测
//   note      → 仅追加文本，不弹任何组件
//   其他 type + run  → 完全自定义处理函数
export const EVENT_TYPES = {
  TEXT: 'text',
  TOKEN: 'token',
  CONFIRM: 'confirm',
  FEEDBACK: 'feedback',
  DONE: 'done',
  ERROR: 'error',
  NOTE: 'note',
}

// 根据事件名解析注册表条目（支持 '*' 兜底）
export function resolveSpec(events, eventName) {
  return (events && events[eventName]) || (events && events['*']) || null
}

// 通用事件声明速写：confirm 与 token 通常需要把 data 映射成可读文案
export const textOf = (d) => (typeof d === 'string' ? d : d?.message ?? null)
