// greeting agent 前端配置 — 事件注册表 + 会话存储 key + 反馈配置
export const agentConfig = {
  // 后端接口前缀（配合 vite proxy 或改绝对地址）
  base: '/api',
  // 会话 ID 的 localStorage key
  sessionStorageKey: 'sentry_greeting_session_id',

  // SSE 事件 → 原语映射（type 触发通用组件，run 支持自定义逻辑）
  events: {
    text: { type: 'text' },
    request_token: { type: 'token' },
    confirm_card: { type: 'confirm' },
    feedback: { type: 'feedback' },
    done: { type: 'done' },
    error: { type: 'error' },
  },

  // 反馈弹窗配置
  feedback: {
    title: '请为本次会话反馈',
    scoreTexts: ['很差', '较差', '一般', '满意', '很满意'],
    positiveTags: ['回复准确', '流程顺畅', '体验不错'],
    neutralTags: ['一般般'],
    negativeTags: ['不够智能', '流程繁琐'],
  },
}
