<template>
  <el-dialog v-model="visible" :title="title" width="420px" :close-on-click-modal="false" @close="handleSkip">
    <div class="feedback-content">
      <el-rate v-model="score" :max="max" show-text :texts="scoreTexts" size="large" />

      <div class="quick-tags">
        <span class="tag-label">快捷评价（点击填入）：</span>
        <div v-for="group in tagGroups" :key="group.className" class="tag-group">
          <span
            v-for="tag in group.items"
            :key="tag"
            :class="['tag', group.className]"
            @click="selectTag(tag)"
          >{{ tag }}</span>
        </div>
      </div>

      <el-input
        v-model="comment"
        type="textarea"
        :placeholder="commentPlaceholder"
        rows="2"
        style="margin-top: 12px"
      />
    </div>
    <template #footer>
      <el-button @click="handleSkip">{{ skipText }}</el-button>
      <el-button type="primary" @click="handleSubmit" :disabled="!score">{{ submitText }}</el-button>
    </template>
  </el-dialog>
</template>

<script setup>
import { ref, computed } from 'vue'
import { ElDialog, ElRate, ElInput, ElButton } from 'element-plus'

const props = defineProps({
  title: { type: String, default: '请为本次会话反馈' },
  max: { type: Number, default: 5 },
  scoreTexts: { type: Array, default: () => ['很差', '较差', '一般', '满意', '很满意'] },
  positiveTags: { type: Array, default: () => ['很智能，明白我要说什么', '回复准确，解决了我的问题', '体验不错，效率很高'] },
  neutralTags: { type: Array, default: () => ['一般般，没什么特别的感觉'] },
  negativeTags: { type: Array, default: () => ['太蠢了，不知道我要干啥', '理解错了我的意思', '回复不够准确', '一直让我重复输入'] },
  commentPlaceholder: { type: String, default: '可选：留下您的评价...' },
  submitText: { type: String, default: '提交' },
  skipText: { type: String, default: '跳过' },
})
const emit = defineEmits(['submit', 'skip'])
const visible = ref(true)
const score = ref(0)
const comment = ref('')

const tagGroups = computed(() => [
  { className: 'positive', items: props.positiveTags },
  { className: 'neutral', items: props.neutralTags },
  { className: 'negative', items: props.negativeTags },
])

function selectTag(tag) {
  comment.value = comment.value ? `${comment.value}；${tag}` : tag
}

function handleSubmit() {
  if (!score.value) return
  visible.value = false
  emit('submit', { score: score.value, comment: comment.value })
}

function handleSkip() {
  visible.value = false
  emit('skip')
}
</script>

<style scoped>
.quick-tags {
  margin-top: 16px;
}
.tag-label {
  font-size: 13px;
  color: #909399;
  margin-bottom: 8px;
  display: block;
}
.tag-group {
  margin-bottom: 6px;
}
.tag {
  display: inline-block;
  padding: 4px 10px;
  margin: 2px 4px 2px 0;
  border-radius: 14px;
  font-size: 12px;
  cursor: pointer;
  user-select: none;
  transition: all 0.2s;
  border: 1px solid transparent;
}
.tag:hover {
  transform: scale(1.05);
}
.tag.positive {
  background: #f0f9eb;
  color: #67c23a;
  border-color: #c2e7b0;
}
.tag.positive:hover {
  background: #e1f3d8;
}
.tag.neutral {
  background: #f4f4f5;
  color: #909399;
  border-color: #d3d4d6;
}
.tag.neutral:hover {
  background: #e9e9eb;
}
.tag.negative {
  background: #fef0f0;
  color: #f56c6c;
  border-color: #fbc4c4;
}
.tag.negative:hover {
  background: #fde2e2;
}
</style>
