<template>
  <div v-if="totalPages > 1" class="pagination">
    <button
      class="pagination-btn"
      :disabled="currentPage <= 1"
      @click="$emit('change', currentPage - 1)"
    >
      上一页
    </button>
    <template v-for="p in visiblePages" :key="p">
      <span v-if="p === '...'" class="pagination-ellipsis">...</span>
      <button
        v-else
        class="pagination-btn"
        :class="{ 'pagination-btn--active': p === currentPage }"
        @click="$emit('change', p as number)"
      >
        {{ p }}
      </button>
    </template>
    <button
      class="pagination-btn"
      :disabled="currentPage >= totalPages"
      @click="$emit('change', currentPage + 1)"
    >
      下一页
    </button>
    <span class="pagination-info">共 {{ total }} 条</span>
  </div>
</template>

<script setup lang="ts">
import { computed } from 'vue'

const props = defineProps<{
  currentPage: number
  totalPages: number
  total: number
}>()

defineEmits<{
  change: [page: number]
}>()

const visiblePages = computed(() => {
  const pages: (number | string)[] = []
  const cp = props.currentPage
  const tp = props.totalPages

  if (tp <= 7) {
    for (let i = 1; i <= tp; i++) pages.push(i)
    return pages
  }

  pages.push(1)
  if (cp > 3) pages.push('...')
  for (let i = Math.max(2, cp - 1); i <= Math.min(tp - 1, cp + 1); i++) {
    pages.push(i)
  }
  if (cp < tp - 2) pages.push('...')
  pages.push(tp)

  return pages
})
</script>

<style scoped>
.pagination {
  display: flex;
  align-items: center;
  justify-content: center;
  gap: 4px;
  padding: 16px 0;
}

.pagination-btn {
  padding: 6px 12px;
  border: 1px solid #ddd;
  background: #fff;
  border-radius: 4px;
  cursor: pointer;
  font-size: 0.85rem;
  color: #2C1810;
  transition: all 0.2s;
}

.pagination-btn:hover:not(:disabled) {
  background: #f5f0ea;
  border-color: #D4A574;
}

.pagination-btn:disabled {
  opacity: 0.4;
  cursor: not-allowed;
}

.pagination-btn--active {
  background: #8B4513;
  color: #fff;
  border-color: #8B4513;
}

.pagination-ellipsis {
  padding: 6px 4px;
  color: #888;
  font-size: 0.85rem;
}

.pagination-info {
  margin-left: 12px;
  color: #888;
  font-size: 0.85rem;
}
</style>
