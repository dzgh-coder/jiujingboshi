<template>
  <div class="citation-card" :class="{ 'citation-card--expanded': expanded }">
    <div class="citation-header" @click="expanded = !expanded">
      <span class="citation-icon">📖</span>
      <span class="citation-title">{{ citation.doc_title }}</span>
      <span v-if="citation.section" class="citation-section">{{ citation.section }}</span>
      <span class="citation-toggle">{{ expanded ? '收起' : '展开' }}</span>
    </div>
    <div v-if="expanded" class="citation-body">
      <p>{{ citation.summary }}</p>
    </div>
  </div>
</template>

<script setup lang="ts">
import { ref } from 'vue'
import type { Citation } from '../../types/chat'

defineProps<{
  citation: Citation
}>()

const expanded = ref(false)
</script>

<style scoped>
.citation-card {
  background: #faf7f2;
  border: 1px solid #e8dfd3;
  border-radius: 8px;
  margin-top: 8px;
  overflow: hidden;
  transition: all 0.2s ease;
}

.citation-card:hover {
  border-color: #D4A574;
}

.citation-header {
  display: flex;
  align-items: center;
  gap: 8px;
  padding: 8px 12px;
  cursor: pointer;
  user-select: none;
  font-size: 0.85rem;
}

.citation-icon {
  font-size: 0.9rem;
}

.citation-title {
  font-weight: 600;
  color: #2C1810;
  flex: 1;
}

.citation-section {
  color: #8B4513;
  font-size: 0.8rem;
  background: rgba(139, 69, 19, 0.08);
  padding: 2px 8px;
  border-radius: 4px;
}

.citation-toggle {
  color: #888;
  font-size: 0.75rem;
}

.citation-body {
  padding: 0 12px 12px;
  font-size: 0.85rem;
  color: #555;
  line-height: 1.6;
  border-top: 1px solid #e8dfd3;
  margin: 0 12px;
}

.citation-body p {
  margin: 8px 0 0;
}
</style>
