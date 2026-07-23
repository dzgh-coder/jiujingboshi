<template>
  <span class="status-badge" :class="`status-badge--${statusType}`">
    {{ label }}
  </span>
</template>

<script setup lang="ts">
import { computed } from 'vue'

const props = defineProps<{
  status: string
}>()

interface StatusMap {
  [key: string]: { type: string; label: string }
}

const statusMap: StatusMap = {
  pending: { type: 'pending', label: '审核中' },
  approved: { type: 'approved', label: '已通过' },
  rejected: { type: 'rejected', label: '已驳回' },
  active: { type: 'active', label: '已发布' },
  archived: { type: 'archived', label: '已归档' },
  draft: { type: 'draft', label: '草稿' },
  completed: { type: 'completed', label: '已完成' },
  running: { type: 'running', label: '运行中' },
  failed: { type: 'failed', label: '失败' },
}

const statusType = computed(() => statusMap[props.status]?.type || 'default')
const label = computed(() => statusMap[props.status]?.label || props.status)
</script>

<style scoped>
.status-badge {
  display: inline-block;
  padding: 2px 10px;
  border-radius: 12px;
  font-size: 0.8rem;
  font-weight: 500;
  white-space: nowrap;
}

.status-badge--pending {
  background: #fff3cd;
  color: #856404;
}

.status-badge--approved,
.status-badge--completed,
.status-badge--active {
  background: #d4edda;
  color: #155724;
}

.status-badge--rejected,
.status-badge--failed {
  background: #f8d7da;
  color: #721c24;
}

.status-badge--running {
  background: #cce5ff;
  color: #004085;
}

.status-badge--archived {
  background: #e2e3e5;
  color: #383d41;
}

.status-badge--draft {
  background: #f0f0f0;
  color: #666;
}

.status-badge--default {
  background: #f0f0f0;
  color: #333;
}
</style>
