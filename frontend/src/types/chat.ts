export interface ChatMessage {
  id: string
  role: 'user' | 'assistant' | 'system'
  content: string
  agentId?: string
  timestamp: Date
  metadata?: Record<string, unknown>
}

export interface ChatEvent {
  type: 'message' | 'error' | 'status' | 'agent_switch'
  payload: unknown
  timestamp: Date
}

export interface ChatSession {
  id: string
  title: string
  messages: ChatMessage[]
  createdAt: Date
  updatedAt: Date
}
