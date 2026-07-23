import { defineStore } from 'pinia'
import { ref } from 'vue'
import type { ChatMessage } from '../types/chat'

export const useChatStore = defineStore('chat', () => {
  const messages = ref<ChatMessage[]>([])
  const isProcessing = ref(false)
  const currentAgentId = ref('general')

  function addMessage(msg: ChatMessage) {
    messages.value.push(msg)
  }

  function clearMessages() {
    messages.value = []
  }

  function setProcessing(val: boolean) {
    isProcessing.value = val
  }

  function setAgent(agentId: string) {
    currentAgentId.value = agentId
  }

  return { messages, isProcessing, currentAgentId, addMessage, clearMessages, setProcessing, setAgent }
})
