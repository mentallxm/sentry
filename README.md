# Sentry Framework — 可复用的人机协作 Agent 脚手架

**Agent 在关键节点停下等待人类介入（确认 / 令牌门 / 输入），人类操作后 Agent 恢复执行并记住进度。**

Sentry 从实战项目沉淀出一套**任何有人机交互的 Agent 都需要的运行时机制**，抽离为独立脚手架。业务方只需声明 `BusinessSpec`（意图、节点、注册表），即可获得完整的 流式 → 中断 → 恢复 → 取消 → 反馈 闭环。

> 技术栈：LangGraph + FastAPI + Vue 3 + Element Plus + MySQL + Redis

## 特性 — 8 件套运行时机制

| 机制 | 解决什么 |
|------|----------|
| **SSE 流式管线** | `id:/event:/data:` 标准流式输出，逐 token 推送给前端打字机 |
| **消息 ID 去重** | 基于 LangGraph 消息稳定 UUID 跟踪已投递，跨子图/多轮绝不重复输出 |
| **中断/恢复编排** | `EventRegistry` 声明"中断长什么样"，`ResumeRegistry` 声明"怎么恢复"，Agent 挂起等人类 |
| **统一取消语义** | `_cancelled` 信号贯通所有中断点，主图统一收尾，用户随时退出当前操作 |
| **会话生命周期** | 3 层超时 + 复活窗口 + 补弹反馈的状态机 |
| **意图→子图路由** | `build_graph(BusinessSpec)` 数据驱动：分类 → 令牌门 → 业务子图 → 收尾 |
| **记忆压缩** | 消息超阈值自动 LLM 摘要，保留最近原文，阈值/保留数/prompt 全可配 |
| **Trace 追踪** | 事件流缓冲 + 调试 CLI 四命令 + SSE 落盘 |

## 快速开始

### 环境要求

- Python ≥ 3.11、Node.js ≥ 18
- MySQL 8.0（本地，端口 3306）、Redis 7（本地，端口 6379）
- DeepSeek API Key（任何 OpenAI 兼容接口均可）

### 后端

```bash
cd sentry-framework/backend
pip install -e .

# 编辑 .env（参考 .env.example），填入 SENTRY_LLM_API_KEY，确认 MySQL/Redis 地址
# 首次启动 lifespan 自动建表（MySQL 需先建 sentry 库）

.venv/Scripts/python -m uvicorn examples.greeting.app:app --port 8000
```

### 前端

```bash
cd sentry-framework/frontend
npm install
npm run dev    # :5173，vite 代理 /api → localhost:8000
```

浏览器打开 `http://localhost:5173`，输入 **「演示」** 体验完整闭环：

```
演示 → 令牌门（输入 1234）→ 真流式逐字输出 → 确认卡片 → 反馈弹窗
```

输入 **「取消」** 或确认框点取消，体验统一取消语义。

### 脚本化驱动（不经过 HTTP）

```bash
cd sentry-framework/backend
.venv/Scripts/python examples/greeting/run_example.py
```

直接调用 `AgentRuntime.handle_message/resume`，打印完整事件流：
`text → request_token → resume(token) → text 流式 → confirm_card → resume(confirm) → feedback → done`。

### 冒烟测试

```bash
cd sentry-framework/backend
.venv/Scripts/python -m pytest tests/ -v   # 流式/中断/取消/反馈 5 断言，进程内运行
```

## 目录结构

```
sentry-framework/
├── README.md                 # 本文件
├── docs/                     # 接入指南 / 机制说明 / 调试指南 / API参考
├── backend/
│   ├── pyproject.toml
│   ├── .env.example          # 全部 SENTRY_ 前缀配置
│   ├── sentry/               # ★ 通用运行时包（不依赖任何业务）
│   │   ├── config.py         # pydantic-settings，前缀可配
│   │   ├── keys.py           # Redis key 工厂（命名空间集中管理）
│   │   ├── models/           # AgentSession / Message / Feedback
│   │   ├── core/             # state / llm_client / memory / dedup / registry
│   │   │                     # interrupt / cancel / token_gate / graph
│   │   ├── service/          # runtime（编排核心）/ persist / scheduler / trace
│   │   ├── api/              # sse 格式 + build_router 端点工厂
│   │   └── debug/            # inspector + cli 调试工具
│   ├── examples/greeting/    # ★ 最小示例（业务声明层）
│   │   ├── business.py       # BusinessSpec 声明
│   │   ├── events.py         # 中断→SSE 事件注册表
│   │   ├── build.py          # build_runtime() 装配
│   │   ├── app.py            # FastAPI app
│   │   └── run_example.py    # 脚本化驱动
│   └── tests/                # 冒烟测试
└── frontend/
    ├── package.json / vite.config.js / index.html
    └── src/
        ├── core/             # ★ 通用前端运行时
        │   ├── api.js        # createApi(base) 端点封装
        │   ├── sse.js        # readSSEStream 单一解析器
        │   ├── typewriter.js # 打字机队列 + waitTypingDone
        │   ├── registry.js   # 事件→原语配置解析
        │   ├── useAgent.js   # 会话+SSE+原语状态整合
        │   └── useSession.js # 会话生命周期（storage key 参数化）
        ├── primitives/       # ★ 通用交互原语
        │   ├── ConfirmDialog.vue   # 确认框（任意 data）
        │   ├── TokenGate.vue       # 令牌门（字段可配，含取消）
        │   └── FeedbackDialog.vue  # 反馈弹窗（文案/标签 props）
        └── examples/greeting/      # 最小示例页面
            ├── App.vue
            └── config.js     # agentConfig 事件注册表
```

## 抽象边界

```
sentry 包 = 通用运行时         ← 不依赖任何业务，词汇全部泛化
  feedback（评分）/ token（令牌门）/ business（业务命名空间）
  Redis key 前缀 sentry:（可配）

business 声明 = 业务插件层      ← 业务方只写这一层
  BusinessSpec + EventRegistry + ResumeRegistry + 节点/子图 + 文案
```

## 文档索引

| 文档 | 内容 |
|------|------|
| [docs/接入指南.md](docs/接入指南.md) | 业务方接入 5 步清单 + 可选能力 |
| [docs/机制说明.md](docs/机制说明.md) | 8 件套机制原理 |
| [docs/调试指南.md](docs/调试指南.md) | CLI 四命令 + 事件流落盘 |
| [docs/API参考.md](docs/API参考.md) | REST/SSE 协议 + Python/前端 API |
