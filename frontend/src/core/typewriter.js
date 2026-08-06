// 模块级打字机队列 — 所有 SSE 流共享，逐字符追加并排队。
let typingQueue = []
let typingActive = false

export const TYPE_SPEED = 50 // 每写 1 个字符后等待的毫秒数

export function typeText(targetMsg, text) {
  return new Promise(resolve => {
    typingQueue.push({ targetMsg, text, resolve })
    if (!typingActive) _processTyping()
  })
}

async function _processTyping() {
  typingActive = true
  while (typingQueue.length > 0) {
    const { targetMsg, text, resolve } = typingQueue.shift()
    for (let i = 0; i < text.length; i++) {
      targetMsg.content += text[i]
      await new Promise(r => setTimeout(r, TYPE_SPEED))
    }
    resolve()
  }
  typingActive = false
}

export function waitTypingDone() {
  return typingActive
    ? new Promise(resolve => {
        const check = () => {
          if (!typingActive) resolve()
          else setTimeout(check, 50)
        }
        check()
      })
    : Promise.resolve()
}
