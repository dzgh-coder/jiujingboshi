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
  type: 'faq_hit' | 'thinking' | 'token' | 'citation' | 'health_reminder' | 'done' | 'error'
  payload: unknown
}

export function parseSSELine(line: string): SSEEvent | null {
  if (!line.startsWith('data: ')) return null
  const data = line.slice(6).trim()
  if (data === '[DONE]' || !data) return null
  try {
    return JSON.parse(data) as SSEEvent
  } catch {
    return null
  }
}

export async function* processSSEStream(
  reader: ReadableStreamDefaultReader<Uint8Array>,
): AsyncGenerator<SSEEvent> {
  const decoder = new TextDecoder()
  let buffer = ''

  while (true) {
    const { done, value } = await reader.read()
    if (done) break

    buffer += decoder.decode(value, { stream: true })
    const lines = buffer.split('\n')
    // Keep the last partial line in the buffer
    buffer = lines.pop() || ''

    for (const line of lines) {
      const event = parseSSELine(line)
      if (event) yield event
    }
  }

  // Process remaining buffer
  if (buffer) {
    const lines = buffer.split('\n')
    for (const line of lines) {
      const event = parseSSELine(line)
      if (event) yield event
    }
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
