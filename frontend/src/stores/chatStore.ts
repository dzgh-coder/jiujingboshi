import { defineStore } from 'pinia'
import { ref, computed } from 'vue'
import type { Message, Citation } from '../types/chat'
import { streamChat, processSSEStream, loadConversationHistory } from '../api/chat'

function generateId(): string {
  return Date.now().toString(36) + Math.random().toString(36).slice(2, 9)
}

export const useChatStore = defineStore('chat', () => {
  const messages = ref<Message[]>([])
  const currentConversationId = ref<string | null>(null)
  const isProcessing = ref(false)
  const isStreaming = ref(false)
  const streamingContent = ref('')
  const currentAgentId = ref('general')
  const error = ref<string | null>(null)

  const lastMessage = computed(() => messages.value[messages.value.length - 1] || null)

  function addMessage(msg: Message) {
    messages.value.push(msg)
  }

  function clearMessages() {
    messages.value = []
    currentConversationId.value = null
  }

  function updateLastAssistant(content: string) {
    const last = messages.value[messages.value.length - 1]
    if (last && last.role === 'assistant') {
      last.content = content
    }
  }

  function appendToLastAssistant(token: string) {
    const last = messages.value[messages.value.length - 1]
    if (last && last.role === 'assistant') {
      last.content += token
    }
  }

  function addCitationToLastAssistant(citation: Citation) {
    const last = messages.value[messages.value.length - 1]
    if (last && last.role === 'assistant') {
      if (!last.citations) last.citations = []
      last.citations.push(citation)
    }
  }

  function setProcessing(val: boolean) {
    isProcessing.value = val
    isStreaming.value = val
  }

  function setAgent(agentId: string) {
    currentAgentId.value = agentId
  }

  function setError(msg: string | null) {
    error.value = msg
  }

  async function sendMessage(query: string, image?: File) {
    setError(null)
    isProcessing.value = true
    isStreaming.value = true

    // Add user message
    const userMsg: Message = {
      id: generateId(),
      role: 'user',
      content: query,
      timestamp: Date.now(),
    }
    if (image) {
      userMsg.imageUrl = URL.createObjectURL(image)
    }
    messages.value.push(userMsg)

    // Prepare assistant message placeholder
    const assistantId = generateId()
    const assistantMsg: Message = {
      id: assistantId,
      role: 'assistant',
      content: '',
      timestamp: Date.now(),
    }
    messages.value.push(assistantMsg)

    try {
      const reader = await streamChat(query, currentConversationId.value, image)

      for await (const event of processSSEStream(reader)) {
        switch (event.type) {
          case 'faq_hit': {
            const payload = event.payload as { hit: boolean; answer: string; sources?: Citation[]; score: number }
            if (!payload.hit) break // 未命中只是探针事件，忽略
            updateLastAssistant(payload.answer)
            if (payload.sources) {
              payload.sources.forEach((c: Citation) => addCitationToLastAssistant(c))
            }
            break
          }
          case 'thinking': {
            // Optionally show thinking indicator
            break
          }
          case 'token': {
            const payload = event.payload as { content: string }
            appendToLastAssistant(payload.content)
            break
          }
          case 'citation': {
            const payload = event.payload as { sources?: Citation[] }
            if (payload.sources) {
              payload.sources.forEach((c: Citation) => addCitationToLastAssistant(c))
            }
            break
          }
          case 'reminder': {
            const payload = event.payload as { message: string }
            // Add health reminder as a system message-like assistant note
            const reminderMsg: Message = {
              id: generateId(),
              role: 'assistant',
              content: '**健康提醒:** ' + payload.message,
              timestamp: Date.now(),
            }
            messages.value.push(reminderMsg)
            break
          }
          case 'done': {
            const payload = event.payload as { conversation_id?: string }
            if (payload.conversation_id) {
              currentConversationId.value = payload.conversation_id
            }
            break
          }
          case 'error': {
            const payload = event.payload as { message: string }
            setError(payload.message || '发生未知错误')
            appendToLastAssistant('\n\n*发生错误，请重试*')
            break
          }
        }
      }
    } catch (err) {
      const msg = err instanceof Error ? err.message : '连接失败'
      setError(msg)
      appendToLastAssistant('\n\n*连接失败，请检查网络后重试*')
    } finally {
      isProcessing.value = false
      isStreaming.value = false
    }
  }

  async function loadHistory(conversationId: string) {
    setError(null)
    currentConversationId.value = conversationId
    try {
      const data = await loadConversationHistory(conversationId)
      messages.value = data.messages.map((m) => ({
        id: m.id || generateId(),
        role: m.role as 'user' | 'assistant',
        content: m.content,
        citations: m.citations,
        imageUrl: m.image_url,
        timestamp: new Date(m.created_at).getTime(),
      }))
    } catch (err) {
      const msg = err instanceof Error ? err.message : '加载历史失败'
      setError(msg)
    }
  }

  return {
    messages,
    currentConversationId,
    isProcessing,
    isStreaming,
    streamingContent,
    currentAgentId,
    error,
    lastMessage,
    addMessage,
    clearMessages,
    sendMessage,
    loadHistory,
    setProcessing,
    setAgent,
    setError,
  }
})
