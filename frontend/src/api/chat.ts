import type { Citation } from '../types/chat'

export async function streamChat(
  query: string,
  conversationId: string | null,
  image?: File,
): Promise<ReadableStreamDefaultReader<Uint8Array>> {
  const token = localStorage.getItem('access_token')

  let body: string
  if (image) {
    const formData = new FormData()
    formData.append('query', query)
    formData.append('image', image)
    if (conversationId) formData.append('conversation_id', conversationId)

    const response = await fetch('http://localhost:8000/api/chat/vision', {
      method: 'POST',
      headers: { Authorization: `Bearer ${token}` },
      body: formData,
    })
    if (!response.ok) throw new Error(`HTTP ${response.status}`)
    return response.body!.getReader()
  } else {
    body = JSON.stringify({ query, conversation_id: conversationId })
    const response = await fetch('http://localhost:8000/api/chat', {
      method: 'POST',
      headers: {
        'Content-Type': 'application/json',
        Authorization: `Bearer ${token}`,
      },
      body,
    })
    if (!response.ok) throw new Error(`HTTP ${response.status}`)
    return response.body!.getReader()
  }
}

export interface SSEEvent {
  type: 'faq_hit' | 'thinking' | 'token' | 'citation' | 'reminder' | 'done' | 'error'
  payload: unknown
}

/**
 * 解析后端的标准 SSE 流。后端每个事件的线格式为：
 *   event: <type>\n
 *   data: <json>\n
 *   \n   (空行分隔事件)
 * 事件名在 `event:` 行，payload 在 `data:` 行 —— 必须跨行配对。
 */
export async function* processSSEStream(
  reader: ReadableStreamDefaultReader<Uint8Array>,
): AsyncGenerator<SSEEvent> {
  const decoder = new TextDecoder()
  let buffer = ''
  let currentEvent = ''

  // 处理单个物理行；data 行时返回一个完整事件，其余返回 null
  const handleLine = (line: string): SSEEvent | null => {
    if (line.startsWith('event:')) {
      currentEvent = line.slice(6).trim()
      return null
    }
    if (line.startsWith('data:')) {
      const data = line.slice(5).trim()
      if (!data || data === '[DONE]') return null
      try {
        return { type: currentEvent as SSEEvent['type'], payload: JSON.parse(data) }
      } catch {
        return null
      }
    }
    if (line === '') {
      currentEvent = '' // 空行 = 一个事件块结束
    }
    return null
  }

  while (true) {
    const { done, value } = await reader.read()
    if (done) break

    buffer += decoder.decode(value, { stream: true })
    const lines = buffer.split('\n')
    // Keep the last partial line in the buffer
    buffer = lines.pop() || ''

    for (const raw of lines) {
      const event = handleLine(raw.replace(/\r$/, ''))
      if (event) yield event
    }
  }

  // Process remaining buffer
  if (buffer.trim()) {
    const event = handleLine(buffer.replace(/\r$/, ''))
    if (event) yield event
  }
}

export async function loadConversationHistory(
  conversationId: string,
): Promise<{ messages: Array<{ id: string; role: string; content: string; citations?: Citation[]; image_url?: string; created_at: string }> }> {
  const token = localStorage.getItem('access_token')
  const response = await fetch(`http://localhost:8000/api/chat/history/${conversationId}`, {
    headers: { Authorization: `Bearer ${token}` },
  })
  if (!response.ok) throw new Error(`HTTP ${response.status}`)
  return response.json()
}

// Speech synthesis – play text as audio
export function speakText(text: string): SpeechSynthesisUtterance | null {
  if (typeof speechSynthesis === 'undefined') return null
  const utterance = new SpeechSynthesisUtterance(text)
  utterance.lang = 'zh-CN'
  utterance.rate = 1.0
  speechSynthesis.speak(utterance)
  return utterance
}
