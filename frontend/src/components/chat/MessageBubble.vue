<template>
  <div class="message-bubble" :class="`message-bubble--${message.role}`">
    <div class="message-header">
      <span class="message-avatar">{{ message.role === 'user' ? '👤' : '🍷' }}</span>
      <span class="message-role">{{ message.role === 'user' ? '我' : '酒经博士' }}</span>
      <span class="message-time">{{ formatTime(message.timestamp) }}</span>
    </div>
    <div v-if="message.imageUrl" class="message-image">
      <img :src="message.imageUrl" alt="用户上传图片" />
    </div>
    <div
      class="message-content"
      :class="{ 'message-content--rendering': isStreaming && message.content === '' }"
      v-html="renderedContent"
    ></div>
    <TypingIndicator v-if="isStreaming && message.role === 'assistant' && message.content === ''" />
    <div v-if="message.citations && message.citations.length > 0" class="message-citations">
      <CitationCard
        v-for="(citation, idx) in message.citations"
        :key="idx"
        :citation="citation"
      />
    </div>
  </div>
</template>

<script setup lang="ts">
import { computed } from 'vue'
import { marked } from 'marked'
import type { Message } from '../../types/chat'
import CitationCard from './CitationCard.vue'
import TypingIndicator from './TypingIndicator.vue'

const props = defineProps<{
  message: Message
  isStreaming?: boolean
}>()

const renderedContent = computed(() => {
  if (!props.message.content) return ''
  return marked(props.message.content) as string
})

function formatTime(ts: number): string {
  const d = new Date(ts)
  return d.toLocaleTimeString('zh-CN', { hour: '2-digit', minute: '2-digit' })
}
</script>

<style scoped>
.message-bubble {
  display: flex;
  flex-direction: column;
  max-width: 80%;
  padding: 12px 16px;
  border-radius: 12px;
  animation: fadeIn 0.3s ease;
}

@keyframes fadeIn {
  from { opacity: 0; transform: translateY(8px); }
  to { opacity: 1; transform: translateY(0); }
}

.message-bubble--user {
  align-self: flex-end;
  background: linear-gradient(135deg, #8B4513, #a0522d);
  color: #fff;
}

.message-bubble--user .message-content :deep(a) {
  color: #ffd4a3;
}

.message-bubble--assistant {
  align-self: flex-start;
  background: #fff;
  border: 1px solid #e8dfd3;
  color: #2C1810;
}

.message-header {
  display: flex;
  align-items: center;
  gap: 6px;
  margin-bottom: 6px;
  font-size: 0.8rem;
}

.message-bubble--user .message-header {
  color: rgba(255, 255, 255, 0.8);
}

.message-bubble--assistant .message-header {
  color: #888;
}

.message-avatar {
  font-size: 0.9rem;
}

.message-role {
  font-weight: 600;
}

.message-time {
  margin-left: auto;
}

.message-image {
  margin-bottom: 8px;
}

.message-image img {
  max-width: 300px;
  max-height: 240px;
  border-radius: 8px;
  object-fit: cover;
}

.message-content {
  line-height: 1.7;
  font-size: 0.95rem;
  word-break: break-word;
}

.message-content--rendering {
  min-height: 20px;
}

.message-content :deep(p) {
  margin: 0 0 8px;
}

.message-content :deep(p:last-child) {
  margin-bottom: 0;
}

.message-content :deep(code) {
  background: rgba(0, 0, 0, 0.06);
  padding: 2px 6px;
  border-radius: 4px;
  font-size: 0.85em;
}

.message-content :deep(pre) {
  background: #f5f0ea;
  padding: 12px;
  border-radius: 8px;
  overflow-x: auto;
  margin: 8px 0;
}

.message-content :deep(blockquote) {
  border-left: 3px solid #D4A574;
  margin: 8px 0;
  padding: 4px 12px;
  color: #666;
}

.message-content :deep(ul), .message-content :deep(ol) {
  padding-left: 20px;
  margin: 4px 0;
}

.message-citations {
  margin-top: 8px;
}
</style>
