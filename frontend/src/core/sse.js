// 单一 SSE 流解析器 — 合并 useSSE.js 与 ChatView.vue 两份重复实现。
// 逐行累积 id:/event:/data: 块，块间空行触发一次回调。
export async function readSSEStream(response, handlers = {}, options = {}) {
  const reader = response.body.getReader()
  const decoder = new TextDecoder()
  let buffer = ''
  let lastEventId = 0
  const blocks = []

  // 累积 data: 多行 → 合并为一个值（SSE 允许多行 data）
  function parseData(raw) {
    if (!raw.length) return null
    const joined = raw.join('\n')
    try {
      return JSON.parse(joined)
    } catch {
      return joined
    }
  }

  function flush(block) {
    if (!block) return
    block.data = parseData(block.raw)
    blocks.push(block)
    const handler = handlers[block.event] ?? handlers['*'] ?? handlers.default
    if (handler) return handler(block.data, block)
  }

  while (true) {
    const { done, value } = await reader.read()
    if (done) break
    buffer += decoder.decode(value, { stream: true })
    const lines = buffer.split('\n')
    buffer = lines.pop() || ''

    let block = null
    for (const line of lines) {
      if (line === '') {
        await flush(block)
        block = null
      } else if (line.startsWith('id: ')) {
        if (!block) block = { id: 0, event: '', raw: [] }
        lastEventId = block.id = parseInt(line.slice(4))
      } else if (line.startsWith('event: ')) {
        if (!block) block = { id: lastEventId, event: '', raw: [] }
        block.event = line.slice(7).trim()
      } else if (line.startsWith('data: ')) {
        if (!block) block = { id: lastEventId, event: '', raw: [] }
        block.raw.push(line.slice(6))
      }
    }
  }

  // 结尾无空行时的残留块
  const pending = buffer.trim()
    ? { event: '', raw: [buffer.replace(/^data: /, '')] }
    : null
  if (pending && buffer.startsWith('data: ')) await flush(pending)

  if (options.onComplete) options.onComplete(blocks)
  return { blocks, lastEventId }
}
