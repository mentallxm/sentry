<template>
  <el-dialog v-model="visible" :title="title" width="400px" :close-on-click-modal="false" @close="handleCancel">
    <div class="confirm-content">
      <el-alert type="warning" :closable="false" show-icon>
        <template #title>
          <div style="white-space: pre-wrap">{{ displayText }}</div>
        </template>
      </el-alert>
    </div>
    <template #footer>
      <el-button @click="handleCancel">{{ cancelText }}</el-button>
      <el-button type="primary" @click="handleConfirm">{{ confirmText }}</el-button>
    </template>
  </el-dialog>
</template>

<script setup>
import { ref, computed } from 'vue'
import { ElDialog, ElAlert, ElButton } from 'element-plus'

const props = defineProps({
  title: { type: String, default: '请确认操作' },
  data: { type: [String, Object], default: '' },
  confirmText: { type: String, default: '确认' },
  cancelText: { type: String, default: '取消' },
})
const emit = defineEmits(['confirm', 'cancel'])
const visible = ref(true)

const displayText = computed(() => {
  if (typeof props.data === 'string') return props.data
  return JSON.stringify(props.data, null, 2)
})

function handleConfirm() {
  visible.value = false
  emit('confirm')
}

function handleCancel() {
  visible.value = false
  emit('cancel')
}
</script>
