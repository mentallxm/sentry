<template>
  <div class="agent-container">
    <div class="agent-header">
      <span class="header-title">Sentry 演示 Agent</span>
      <span class="header-hint">输入「演示」体验 流式 → 令牌门 → 确认 → 反馈 闭环</span>
    </div>

    <div class="agent-messages" ref="msgContainer">
      <div v-for="(msg, idx) in messages" :key="idx" :class="['msg-row', msg.role]">
        <div :class="['msg', msg.role]">
          <span v-if="msg.content">{{ msg.content }}</span>
          <span v-else-if="msg.role === 'assistant' && isStreaming" class="typing-dots">
            <i></i><i></i><i></i>
          </span>
        </div>
      </div>
    </div>

    <div class="agent-input">
      <el-input
        v-model="inputText"
        placeholder="输入消息，Enter 发送..."
        @keyup.enter="handleSend"
        :disabled="inputDisabled"
      />
      <el-button type="primary" @click="handleSend" :disabled="inputDisabled || !inputText.trim()">发送</el-button>
    </div>

    <TokenGate
      v-if="ui.showToken"
      title="请输入令牌（示例：1234）"
      identLabel="标识"
      identPlaceholder="可选标识"
      codeLabel="令牌"
      codePlaceholder="示例令牌 1234"
      @submit="(payload) => resume('token', payload)"
      @cancel="resume('cancel')"
    />

    <ConfirmDialog
      v-if="ui.showConfirm"
      :data="ui.confirmData"
      title="请确认"
      @confirm="resume('confirm')"
      @cancel="resume('cancel')"
    />

    <FeedbackDialog
      v-if="ui.showFeedback"
      :title="config.feedback.title"
      :score-texts="config.feedback.scoreTexts"
      :positive-tags="config.feedback.positiveTags"
      :neutral-tags="config.feedback.neutralTags"
      :negative-tags="config.feedback.negativeTags"
      @submit="onFeedback"
      @skip="ui.showFeedback = false"
    />
  </div>
</template>

<script setup>
import { ref, nextTick, watch, onMounted, onUnmounted } from 'vue'
import { ElInput, ElButton } from 'element-plus'
import { useAgent } from '../../core/useAgent.js'
import { agentConfig as config } from './config.js'
import TokenGate from '../../primitives/TokenGate.vue'
import ConfirmDialog from '../../primitives/ConfirmDialog.vue'
import FeedbackDialog from '../../primitives/FeedbackDialog.vue'

const { messages, isStreaming, ui, inputDisabled, init, sendMessage, resume, submitFeedback } = useAgent(config)

const inputText = ref('')
const msgContainer = ref(null)

function scrollToBottom() {
  nextTick(() => {
    const el = msgContainer.value
    if (el) el.scrollTop = el.scrollHeight
  })
}

async function handleSend() {
  if (!inputText.value.trim() || inputDisabled.value) return
  const text = inputText.value
  inputText.value = ''
  await sendMessage(text)
  scrollToBottom()
}

async function onFeedback({ score, comment }) {
  await submitFeedback(score, comment)
  scrollToBottom()
}

// 消息与弹窗变化时滚动到底部
watch([messages, () => ui.showConfirm, () => ui.showToken, () => ui.showFeedback], scrollToBottom)

onMounted(async () => {
  await init()
  messages.value.push({ role: 'assistant', content: '你好！我是 Sentry 演示 Agent。输入「演示」体验完整闭环。' })
  scrollToBottom()
})
</script>

<style scoped>
.agent-container {
  display: flex;
  flex-direction: column;
  height: 100vh;
  max-width: 720px;
  margin: 0 auto;
}
.agent-header {
  padding: 12px 16px;
  background: #409eff;
  color: #fff;
  font-size: 17px;
  font-weight: 600;
  display: flex;
  align-items: baseline;
  justify-content: space-between;
  gap: 12px;
}
.header-hint {
  font-size: 12px;
  font-weight: 400;
  opacity: 0.9;
}
.agent-messages {
  flex: 1;
  overflow-y: auto;
  padding: 16px;
}
.msg-row {
  display: flex;
  margin: 8px 0;
}
.msg-row.user {
  justify-content: flex-end;
}
.msg-row.assistant {
  justify-content: flex-start;
}
.msg {
  padding: 10px 14px;
  border-radius: 12px;
  max-width: 70%;
  white-space: pre-wrap;
}
.msg.user {
  background: #409eff;
  color: #fff;
}
.msg.assistant {
  background: #f0f2f5;
}
.agent-input {
  display: flex;
  gap: 8px;
  padding: 12px;
  border-top: 1px solid #e5e7eb;
}
.typing-dots {
  display: inline-flex;
  gap: 6px;
  align-items: center;
  padding: 4px 0;
}
.typing-dots i {
  display: block;
  width: 10px;
  height: 10px;
  border-radius: 50%;
  background: #409eff;
  animation: dotBounce 1.2s infinite ease-in-out both;
}
.typing-dots i:nth-child(1) {
  animation-delay: 0s;
}
.typing-dots i:nth-child(2) {
  animation-delay: 0.2s;
}
.typing-dots i:nth-child(3) {
  animation-delay: 0.4s;
}
@keyframes dotBounce {
  0%, 60%, 100% {
    opacity: 0.15;
    transform: scale(0.6);
  }
  30% {
    opacity: 1;
    transform: scale(1);
  }
}
</style>
