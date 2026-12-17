<script setup lang="ts">
/** Adapted from Yudao ContentWrap (MIT), upstream 09932226. */
import { ElCard, ElTooltip } from 'element-plus'
import { QuestionFilled } from '@element-plus/icons-vue'

defineOptions({ name: 'ContentWrap' })
withDefaults(defineProps<{ title?: string; message?: string; bodyStyle?: Record<string, string> }>(), {
  title: '',
  message: '',
  bodyStyle: () => ({ padding: '18px 20px' })
})
</script>

<template>
  <ElCard :body-style="bodyStyle" class="content-wrap" shadow="never">
    <template v-if="title" #header>
      <div class="wrap-header">
        <strong>{{ title }}</strong>
        <ElTooltip v-if="message" :content="message" placement="right">
          <el-icon><QuestionFilled /></el-icon>
        </ElTooltip>
        <slot name="header"></slot>
      </div>
    </template>
    <slot></slot>
  </ElCard>
</template>
