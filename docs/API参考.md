# API 参考 — REST / SSE 协议 + Python / 前端 API

## REST 端点（`build_router(runtime, prefix="/api")` 生成）

非 SSE 端点统一返回 `{code, message, data, trace_id}`。

| 方法 | 路径 | 说明 | SSE? |
|------|------|------|------|
| POST | `/api/session` | 创建会话，body 可为空 | 否 |
| POST | `/api/chat/{session_id}` | 发送消息 `{message}` | **是** |
| POST | `/api/chat/{session_id}/resume` | 中断恢复 `{action, data}` | **是** |
| POST | `/api/feedback/{session_id}` | 提交反馈 `{score 1-5, comment?}` | 否 |
| GET | `/api/session/{session_id}/state` | 查询会话状态/快照 | 否 |
| GET | `/api/session/{session_id}/messages` | 历史消息 `?limit&offset`，data 为列表 | 否 |
| POST | `/api/token/check` | 令牌预校验 `{ident, code}`（提供 token_validator 时挂载） | 否 |

### 请求/响应示例

```bash
# 创建会话
curl -X POST http://localhost:8000/api/session -H "Content-Type: application/json" -d '{}'
# → {"code":0,"message":"ok","data":{"session_id":"...","status":"active"},"trace_id":""}

# 发送消息（SSE 流式）
curl -N -X POST http://localhost:8000/api/chat/{sid} \
  -H "Content-Type: application/json" -d '{"message":"演示"}'

# 中断恢复（SSE 流式）
curl -N -X POST http://localhost:8000/api/chat/{sid}/resume \
  -H "Content-Type: application/json" -d '{"action":"token","data":{"code":"1234"}}'

# 提交反馈
curl -X POST http://localhost:8000/api/feedback/{sid} \
  -H "Content-Type: application/json" -d '{"score":5,"comment":"很好"}'
```

## SSE 协议

### 格式

标准 SSE 块，`data` 为 JSON 编码（`ensure_ascii=False`）：

```
id: <序号，可选>
event: <事件名>
data: <JSON>

```

### 事件表（greeting 示例）

| event | data | 前端行为 |
|-------|------|----------|
| `text` | `"字符串"` | 打字机追加到当前助手气泡 |
| `request_token` | `{"message","ident"}` | 弹出 TokenGate |
| `confirm_card` | `"确认执行演示操作吗？"` | 弹出 ConfirmDialog |
| `feedback` | `"请为本次会话反馈"` | 弹出 FeedbackDialog |
| `done` | `{"waiting": bool}` | 本轮结束；`waiting=true` 表示停在中断，下次发送走 resume |
| `error` | `"消息"` | 显示错误（含会话失效检测） |

事件名由业务 `EventRegistry` 声明，可扩展任意新事件。

## Python API

### BusinessSpec（core/graph.py）

| 字段 | 类型 | 说明 |
|------|------|------|
| `intents` | `list[str]` | 意图枚举 |
| `classify_prompt` | `str` | 分类器 prompt（要求输出 JSON 意图） |
| `clarify_prompt` | `str` | 澄清追问 prompt |
| `give_up_text` | `str` | 澄清超限放弃文案 |
| `routes` | `dict[str,str]` | 意图 → 节点/子图名 |
| `requires_token` | `set[str]` | 需先过令牌门的意图 |
| `nodes` | `dict[str, Callable\|CompiledStateGraph]` | 业务节点/子图 |
| `simple_texts` | `dict[str,str]` | 意图 → 直接回复 |
| `simple_node` | `Callable\|None` | 自定义 simple 节点 |
| `after_node` | `Callable\|None` | 统一收尾钩子（清状态/链式跳转） |
| `cancel_text` | `str` | 取消收尾文案，默认"好的，已取消当前操作。" |
| `max_clarify` | `int` | 最大澄清轮数，默认 3 |
| `state_cls` | `Type` | 状态类，默认 `AgentState` |
| `checkpointer` | `BaseCheckpointSaver\|None` | 默认 MemorySaver，可换 MySQL |

### 中断构造（core/interrupt.py）

| 函数 | 用途 |
|------|------|
| `confirm(message)` | 确认中断 → 前端 ConfirmDialog |
| `token(message, ident=None)` | 令牌门中断 → 前端 TokenGate |
| `reply(message)` | 普通输入中断 → 未注册时默认 wait_reply |

### 注册表（core/registry.py）

```python
@dataclass(frozen=True)
class InterruptSpec:
    key: str                    # 中断负载的 sse_event 字段值
    snapshot: str               # Redis 快照 interrupt 名（wait_xxx）
    event: str                  # 下发前端的 SSE 事件名
    data: Callable[[dict], Any] | None = None   # 负载→data；None 透传

@dataclass
class ResumeHandler:
    name: str
    build: Callable[[Redis, str, dict], Awaitable[dict]]   # → resume_value
```

内置 resume handler：`confirm` / `cancel` / `reply` / `token`（提供 token_validator 时）。

### AgentRuntime（service/runtime.py）

```python
runtime.handle_message(session_id, message)   # 异步生成器 → SSE 事件 dict
runtime.resume(session_id, action, data)      # 异步生成器 → SSE 事件 dict
runtime.get_state(session_id)                 # 状态 + Redis 快照
```

构造函数全注入：`graph / event_registry / resume_registry / cancel_detector / llm / persist / redis / keys / trace / token_validator / stream_log_path`。

### LLM（core/llm_client.py）

`LLM()` 从 `settings.llm_model` 收敛模型名，提供 `complete` / `json` / `stream_text`（真流式推 stream_queue）/ `detect_cancel`。

## 前端 API

### agentConfig（examples/greeting/config.js）

```js
{
  base: '/api',                     // vite proxy 或绝对地址
  sessionStorageKey: 'sentry_greeting_session_id',
  events: {                         // SSE 事件 → 原语
    text:          { type: 'text' },
    request_token: { type: 'token' },
    confirm_card:  { type: 'confirm' },
    feedback:      { type: 'feedback' },
    done:          { type: 'done' },
    error:         { type: 'error' },
    // 自定义：{ type: 'custom', run: (ctx, data, block) => {...} }
  },
  feedback: { title, scoreTexts, positiveTags, neutralTags, negativeTags },
  sessionExpiredKeywords: ['会话不存在', '会话已结束', '会话已归档'],
}
```

### useAgent 返回值

| 成员 | 说明 |
|------|------|
| `messages` | 消息数组 `{role, content}` |
| `isStreaming` | 流式进行中 |
| `ui` | `{showToken, showConfirm, showFeedback, confirmData, error, waitingReply, feedbackShown}` |
| `inputDisabled` | 计算属性：流式中或弹窗中禁用输入 |
| `init()` | 初始化会话（复用/重建） |
| `sendMessage(text)` | 发送；中断中自动走 reply resume |
| `resume(action, data)` | 中断恢复 |
| `submitFeedback(score, comment)` | 提交反馈 |

### core 模块

| 模块 | 导出 | 职责 |
|------|------|------|
| `api.js` | `createApi(base)` | 端点封装（chat/resume/feedback/state） |
| `sse.js` | `readSSEStream(resp, handlers)` | 单一 SSE 解析器，支持 `*` 兜底 |
| `typewriter.js` | `typeText / waitTypingDone` | 模块级打字机队列 |
| `registry.js` | `EVENT_TYPES / resolveSpec` | 事件→原语配置解析 |
| `useAgent.js` | `useAgent(config)` | 会话+SSE+原语整合 |
| `useSession.js` | `useSession({storageKey, base})` | 会话生命周期 |

### primitives 组件

| 组件 | props | emits |
|------|-------|-------|
| `ConfirmDialog` | `title / data(String\|Object) / confirmText / cancelText` | `confirm` / `cancel` |
| `TokenGate` | `title / identLabel / codeLabel / sendable / onSend / ...` | `submit({ident, code})` / `cancel` |
| `FeedbackDialog` | `title / scoreTexts / positiveTags / neutralTags / negativeTags / ...` | `submit({score, comment})` / `skip` |

三个组件均**纯通用**（不依赖业务 API），由使用方通过 `useAgent.resume/submitFeedback` 驱动。
