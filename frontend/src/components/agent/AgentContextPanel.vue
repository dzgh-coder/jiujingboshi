<template>
  <div class="agent-context-panel">
    <div v-if="currentAgent && currentAgent.contextPanel" class="context-content">
      <component :is="currentAgent.contextPanel" />
    </div>
    <div v-else-if="agentDescription" class="context-description">
      <span class="context-icon">{{ currentAgent?.icon }}</span>
      <p class="context-name">{{ currentAgent?.name }}</p>
      <p class="context-desc">{{ currentAgent?.description }}</p>
    </div>
  </div>
</template>

<script setup lang="ts">
import { computed } from 'vue'
import { getAgent } from './registry'
import { useChatStore } from '../../stores/chatStore'

const chatStore = useChatStore()
const currentAgent = computed(() => getAgent(chatStore.currentAgentId))
const agentDescription = computed(() => !!currentAgent.value)
</script>

<style scoped>
.agent-context-panel {
  padding: 16px;
  background: #fafaf5;
  border-radius: 8px;
  margin: 8px 16px;
  min-height: 60px;
}

.context-description {
  display: flex;
  flex-direction: column;
  align-items: center;
  text-align: center;
  gap: 4px;
}

.context-icon {
  font-size: 2rem;
  margin-bottom: 4px;
}

.context-name {
  font-weight: 600;
  color: #2C1810;
  margin: 0;
}

.context-desc {
  font-size: 0.85rem;
  color: #888;
  margin: 0;
}
</style>
