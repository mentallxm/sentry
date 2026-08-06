<template>
  <el-dialog v-model="visible" :title="title" width="380px" :close-on-click-modal="false" @close="handleCancel">
    <el-form @submit.prevent>
      <el-form-item :label="identLabel">
        <div class="ident-row">
          <el-input v-model="ident" :placeholder="identPlaceholder" />
          <el-button
            v-if="sendable"
            class="send-btn"
            type="primary"
            :disabled="cooldown > 0"
            :loading="sending"
            @click="handleSend"
          >
            {{ cooldown > 0 ? `${cooldown}s 后重发` : sendLabel }}
          </el-button>
        </div>
      </el-form-item>
      <el-form-item :label="codeLabel">
        <el-input v-model="code" :placeholder="codePlaceholder" />
      </el-form-item>
    </el-form>
    <template #footer>
      <el-button @click="handleSubmit" :disabled="!code" type="primary">{{ submitLabel }}</el-button>
      <el-button @click="handleCancel">{{ cancelText }}</el-button>
    </template>
  </el-dialog>
</template>

<script setup>
import { ref } from 'vue'
import { ElDialog, ElForm, ElFormItem, ElInput, ElButton, ElMessage } from 'element-plus'

const props = defineProps({
  title: { type: String, default: '请输入令牌' },
  identLabel: { type: String, default: '标识' },
  identPlaceholder: { type: String, default: '' },
  codeLabel: { type: String, default: '令牌' },
  codePlaceholder: { type: String, default: '' },
  sendLabel: { type: String, default: '发送' },
  submitLabel: { type: String, default: '验证' },
  cancelText: { type: String, default: '取消' },
  // 是否显示"发送"按钮（业务可选配置；例如发送验证码）
  sendable: { type: Boolean, default: false },
  // 发送回调：async (ident) => { ok, error? }，返回 false/抛出表示失败
  onSend: { type: Function, default: null },
  cooldownSeconds: { type: Number, default: 60 },
})

const emit = defineEmits(['submit', 'cancel'])
const visible = ref(true)
const ident = ref('')
const code = ref('')
const cooldown = ref(0)
const sending = ref(false)
let cancelling = false // 防止关闭后重复 emit

async function handleSend() {
  if (!ident.value) return
  if (!props.onSend) return
  sending.value = true
  try {
    const result = await props.onSend(ident.value)
    if (result?.ok !== false) {
      cooldown.value = props.cooldownSeconds
      const timer = setInterval(() => {
        cooldown.value--
        if (cooldown.value <= 0) clearInterval(timer)
      }, 1000)
    } else {
      ElMessage.error(result?.error || '发送失败，请稍后重试')
    }
  } catch {
    ElMessage.error('发送失败，请稍后重试')
  } finally {
    sending.value = false
  }
}

function handleSubmit() {
  if (!code.value) return
  visible.value = false
  emit('submit', { ident: ident.value, code: code.value })
}

function handleCancel() {
  cancelling = true
  visible.value = false
  emit('cancel')
}

// 右上角 X 关闭 → 同样视为取消当前操作
function handleClose() {
  if (!cancelling) emit('cancel')
  cancelling = false
}
</script>

<style scoped>
.ident-row {
  display: flex;
  gap: 8px;
  width: 100%;
}
.ident-row .el-input {
  flex: 1;
}
.send-btn {
  flex-shrink: 0;
}
</style>
