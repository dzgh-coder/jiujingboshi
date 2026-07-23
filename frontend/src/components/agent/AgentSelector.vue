<template>
  <div class="agent-selector">
    <button
      v-for="agent in allAgents"
      :key="agent.id"
      class="agent-pill"
      :class="{
        'agent-pill--active': agent.id === currentAgentId,
        'agent-pill--disabled': !isAgentAvailable(agent.id),
      }"
      :disabled="!isAgentAvailable(agent.id)"
      @click="selectAgent(agent.id)"
    >
      <span class="agent-pill-icon">{{ agent.icon }}</span>
      <span class="agent-pill-name">{{ agent.name }}</span>
      <span v-if="!isAgentAvailable(agent.id)" class="agent-pill-badge">即将上线</span>
    </button>
  </div>
</template>

<script setup lang="ts">
import { computed } from 'vue'
import { getAllAgents } from './registry'
import { useChatStore } from '../../stores/chatStore'

const chatStore = useChatStore()

const allAgents = computed(() => getAllAgents())
const currentAgentId = computed(() => chatStore.currentAgentId)

const availableAgents = ['general']

function isAgentAvailable(id: string): boolean {
  return availableAgents.includes(id)
}

function selectAgent(id: string) {
  if (isAgentAvailable(id)) {
    chatStore.setAgent(id)
  }
}
</script>

<style scoped>
.agent-selector {
  display: flex;
  gap: 8px;
  padding: 8px 16px;
  flex-wrap: wrap;
  border-bottom: 1px solid #f0ebe3;
}

.agent-pill {
  display: flex;
  align-items: center;
  gap: 4px;
  padding: 6px 14px;
  border: 1px solid #e8dfd3;
  border-radius: 20px;
  background: #fff;
  cursor: pointer;
  font-size: 0.85rem;
  color: #2C1810;
  transition: all 0.2s;
}

.agent-pill:hover:not(:disabled) {
  border-color: #D4A574;
  background: rgba(212, 165, 116, 0.06);
}

.agent-pill--active {
  background: linear-gradient(135deg, #8B4513, #722F37);
  color: #fff;
  border-color: transparent;
}

.agent-pill--disabled {
  opacity: 0.5;
  cursor: not-allowed;
  background: #f8f8f8;
  color: #aaa;
}

.agent-pill-icon {
  font-size: 0.95rem;
}

.agent-pill-badge {
  font-size: 0.65rem;
  background: rgba(0, 0, 0, 0.06);
  padding: 1px 6px;
  border-radius: 8px;
  color: #999;
}

.agent-pill--active .agent-pill-badge {
  background: rgba(255, 255, 255, 0.2);
  color: rgba(255, 255, 255, 0.8);
}
</style>
