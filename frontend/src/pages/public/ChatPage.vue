<template>
  <div class="chat-page">
    <NavBar />
    <div class="chat-body">
      <AgentSelector />
      <AgentContextPanel />
      <ChatContainer
        :messages="chatStore.messages"
        :is-streaming="chatStore.isStreaming"
        @quick-prompt="handleQuickPrompt"
      />
    </div>
    <div class="chat-input-area">
      <div v-if="chatStore.error" class="chat-error">{{ chatStore.error }}</div>
      <ImageUploader @file="handleImageSelected" @clear="imageFile = null" />
      <div class="input-row">
        <textarea
          ref="inputRef"
          v-model="inputText"
          class="chat-textarea"
          :placeholder="currentPlaceholder"
          rows="1"
          :disabled="chatStore.isProcessing"
          @keydown.enter.exact.prevent="handleSend"
          @input="autoResize"
        ></textarea>
        <button
          class="send-btn"
          :disabled="!canSend || chatStore.isProcessing"
          @click="handleSend"
        >
          {{ chatStore.isProcessing ? '...' : '发送' }}
        </button>
      </div>
      <div class="input-hint">
        按 Enter 发送  |  Shift+Enter 换行
      </div>
    </div>
  </div>
</template>

<script setup lang="ts">
import { ref, computed, nextTick, onMounted } from 'vue'
import { useChatStore } from '../../stores/chatStore'
import { getAgent } from '../../components/agent/registry'
import NavBar from '../../components/common/NavBar.vue'
import ChatContainer from '../../components/chat/ChatContainer.vue'
import AgentSelector from '../../components/agent/AgentSelector.vue'
import AgentContextPanel from '../../components/agent/AgentContextPanel.vue'
import ImageUploader from '../../components/chat/ImageUploader.vue'

const chatStore = useChatStore()

const inputText = ref('')
const inputRef = ref<HTMLTextAreaElement | null>(null)
const imageFile = ref<File | null>(null)

const canSend = computed(() => inputText.value.trim().length > 0)
const currentPlaceholder = computed(() => {
  const agent = getAgent(chatStore.currentAgentId)
  return agent?.inputEnhancer?.placeholder || '输入你的酒类问题...'
})

function handleSend() {
  const text = inputText.value.trim()
  if (!text || chatStore.isProcessing) return

  chatStore.sendMessage(text, imageFile.value || undefined)
  inputText.value = ''
  imageFile.value = null

  nextTick(() => {
    autoResize()
  })
}

function handleQuickPrompt(prompt: string) {
  inputText.value = prompt
  nextTick(() => {
    inputRef.value?.focus()
  })
}

function handleImageSelected(file: File) {
  imageFile.value = file
}

function autoResize() {
  nextTick(() => {
    if (inputRef.value) {
      inputRef.value.style.height = 'auto'
      inputRef.value.style.height = Math.min(inputRef.value.scrollHeight, 150) + 'px'
    }
  })
}

onMounted(() => {
  inputRef.value?.focus()
})
</script>

<style scoped>
.chat-page {
  display: flex;
  flex-direction: column;
  height: 100vh;
  background: #fafaf5;
}

.chat-body {
  flex: 1;
  display: flex;
  flex-direction: column;
  overflow: hidden;
}

.chat-error {
  color: #c0392b;
  font-size: 0.8rem;
  padding: 4px 16px;
  background: #fdf2f2;
  border-radius: 4px;
  margin: 0 16px 8px;
}

.chat-input-area {
  padding: 12px 16px 16px;
  background: #fff;
  border-top: 1px solid #eee;
}

.input-row {
  display: flex;
  gap: 8px;
  align-items: flex-end;
}

.chat-textarea {
  flex: 1;
  padding: 10px 14px;
  border: 1px solid #ddd;
  border-radius: 8px;
  font-size: 0.95rem;
  line-height: 1.5;
  resize: none;
  outline: none;
  font-family: inherit;
  max-height: 150px;
  transition: border-color 0.2s;
}

.chat-textarea:focus {
  border-color: #D4A574;
  box-shadow: 0 0 0 3px rgba(212, 165, 116, 0.12);
}

.chat-textarea:disabled {
  background: #f8f8f8;
}

.send-btn {
  padding: 10px 20px;
  background: linear-gradient(135deg, #722F37, #8B4513);
  color: #fff;
  border: none;
  border-radius: 8px;
  font-size: 0.95rem;
  font-weight: 600;
  cursor: pointer;
  transition: opacity 0.2s;
  white-space: nowrap;
}

.send-btn:hover:not(:disabled) {
  opacity: 0.92;
}

.send-btn:disabled {
  opacity: 0.5;
  cursor: not-allowed;
}

.input-hint {
  font-size: 0.7rem;
  color: #bbb;
  text-align: right;
  margin-top: 4px;
}
</style>
