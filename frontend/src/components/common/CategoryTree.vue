<template>
  <ul class="tree-list">
    <li v-for="category in categories" :key="category.id" class="tree-item">
      <div
        class="tree-node"
        :class="{ 'tree-node--selected': selectedId === category.id }"
        @click="handleSelect(category)"
      >
        <span
          v-if="category.children && category.children.length > 0"
          class="tree-toggle"
          @click.stop="toggleExpand(category.id)"
        >
          {{ expandedIds.has(category.id) ? '▼' : '▶' }}
        </span>
        <span v-else class="tree-toggle tree-toggle--empty"></span>
        <span class="tree-label">{{ category.name }}</span>
      </div>
      <CategoryTree
        v-if="category.children && category.children.length > 0 && expandedIds.has(category.id)"
        :categories="category.children"
        :selected-id="selectedId"
        :level="(level || 0) + 1"
        @select="$emit('select', $event)"
      />
    </li>
  </ul>
</template>

<script setup lang="ts">
import { ref } from 'vue'
import type { KnowledgeCategory } from '../../types/knowledge'

defineProps<{
  categories: KnowledgeCategory[]
  selectedId?: number | null
  level?: number
}>()

const emit = defineEmits<{
  select: [category: KnowledgeCategory]
}>()

const expandedIds = ref(new Set<number>())

function toggleExpand(id: number) {
  if (expandedIds.value.has(id)) {
    expandedIds.value.delete(id)
  } else {
    expandedIds.value.add(id)
  }
}

function handleSelect(category: KnowledgeCategory) {
  toggleExpand(category.id)
  emit('select', category)
}
</script>

<script lang="ts">
export default {
  name: 'CategoryTree',
}
</script>

<style scoped>
.tree-list {
  list-style: none;
  padding: 0;
  margin: 0;
}

.tree-item {
  margin: 0;
}

.tree-node {
  display: flex;
  align-items: center;
  gap: 4px;
  padding: 6px 8px;
  border-radius: 4px;
  cursor: pointer;
  transition: background 0.15s;
  font-size: 0.9rem;
  color: #2C1810;
}

.tree-node:hover {
  background: #f5f0ea;
}

.tree-node--selected {
  background: rgba(139, 69, 19, 0.1);
  color: #8B4513;
  font-weight: 600;
}

.tree-toggle {
  width: 16px;
  font-size: 0.6rem;
  color: #888;
  flex-shrink: 0;
  text-align: center;
}

.tree-toggle--empty {
  visibility: hidden;
}

.tree-label {
  flex: 1;
}
</style>
