<template>
  <div class="citation-card">
    <div class="citation-header">
      <span class="citation-icon">📖</span>
      <span class="citation-index">[{{ citation.index }}]</span>
      <span class="citation-title">{{ citation.label }}</span>
    </div>
  </div>
</template>

<script setup lang="ts">
import type { Citation } from '../../types/chat'

defineProps<{
  citation: Citation
}>()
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
  gap: 6px;
  padding: 8px 12px;
  font-size: 0.85rem;
}

.citation-icon {
  font-size: 0.9rem;
}

.citation-index {
  color: #8b4513;
  font-weight: 600;
  flex-shrink: 0;
}

.citation-title {
  color: #2c1810;
  flex: 1;
}
</style>
