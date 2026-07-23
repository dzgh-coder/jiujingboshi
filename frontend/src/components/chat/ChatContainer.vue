<template>
  <div ref="containerRef" class="chat-container">
    <div v-if="messages.length === 0" class="chat-empty">
      <div class="empty-icon">🍷</div>
      <h2>欢迎来到酒经博士</h2>
      <p>我是你的专业酒类知识助手，有什么关于酒的问题可以随时问俄。</p>
      <div class="quick-prompts">
        <button
          v-for="prompt in quickPrompts"
          :key="prompt"
          class="quick-prompt-btn"
          @click="$emit('quickPrompt', prompt)"
        >
          {{ prompt }}
        </button>
      </div>
    </div>
    <template v-else>
      <MessageBubble
        v-for="msg in messages"
        :key="msg.id"
        :message="msg"
        :is-streaming="isStreaming && msg.id === lastMessageId"
      />
    </template>
    <div v-if="isStreaming && isLastEmpty" class="streaming-pending">
      <TypingIndicator />
    </div>
    <div ref="scrollAnchor" class="scroll-anchor"></div>
  </div>
</template>

<script setup lang="ts">
import { ref, computed, watch, nextTick, onMounted } from 'vue'
import type { Message } from '../../types/chat'
import MessageBubble from './MessageBubble.vue'
import TypingIndicator from './TypingIndicator.vue'

const props = defineProps<{
  messages: Message[]
  isStreaming: boolean
}>()

defineEmits<{
  quickPrompt: [prompt: string]
}>()

const containerRef = ref<HTMLElement | null>(null)
const scrollAnchor = ref<HTMLElement | null>(null)

void containerRef

const quickPrompts = [
  '茅台酒的历史和酿造工艺',
  '如何正确品鉴葡萄酒？',
  '黄酒的营养价值有哪些？',
  '不同烈性酒的分类介绍',
]

const lastMessageId = computed(() => {
  return props.messages.length > 0 ? props.messages[props.messages.length - 1].id : null
})

const isLastEmpty = computed(() => {
  const last = props.messages[props.messages.length - 1]
  return last && last.role === 'assistant' && last.content === ''
})

function scrollToBottom() {
  nextTick(() => {
    scrollAnchor.value?.scrollIntoView({ behavior: 'smooth' })
  })
}

watch(
  () => props.messages.length,
  () => scrollToBottom(),
)

watch(
  () => {
    const last = props.messages[props.messages.length - 1]
    return last ? last.content : ''
  },
  () => {
    if (props.isStreaming) {
      nextTick(() => {
        scrollAnchor.value?.scrollIntoView({ behavior: 'auto' })
      })
    }
  },
)

onMounted(() => {
  scrollToBottom()
})
</script>

<style scoped>
.chat-container {
  flex: 1;
  overflow-y: auto;
  padding: 20px;
  display: flex;
  flex-direction: column;
  gap: 16px;
}

.chat-empty {
  flex: 1;
  display: flex;
  flex-direction: column;
  align-items: center;
  justify-content: center;
  text-align: center;
  color: #2C1810;
  padding: 40px 20px;
}

.empty-icon {
  font-size: 3rem;
  margin-bottom: 16px;
}

.chat-empty h2 {
  margin: 0 0 8px;
  font-size: 1.5rem;
  color: #722F37;
}

.chat-empty p {
  color: #888;
  margin: 0 0 24px;
  max-width: 400px;
}

.quick-prompts {
  display: flex;
  flex-wrap: wrap;
  gap: 8px;
  justify-content: center;
  max-width: 500px;
}

.quick-prompt-btn {
  padding: 8px 16px;
  border: 1px solid #D4A574;
  border-radius: 20px;
  background: #fff;
  color: #8B4513;
  cursor: pointer;
  font-size: 0.85rem;
  transition: all 0.2s;
}

.quick-prompt-btn:hover {
  background: rgba(139, 69, 19, 0.08);
  border-color: #8B4513;
}

.streaming-pending {
  align-self: flex-start;
  padding: 4px 16px;
}

.scroll-anchor {
  height: 1px;
}
</style>
