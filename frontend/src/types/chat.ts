export interface Citation {
  index: number
  label: string
}

export interface Message {
  id: string
  role: 'user' | 'assistant'
  content: string
  citations?: Citation[]
  imageUrl?: string
  timestamp: number
}

export interface ChatEvent {
  type: 'faq_hit' | 'thinking' | 'token' | 'citation' | 'reminder' | 'done' | 'error'
  payload: unknown
}

export interface ChatSession {
  id: string
  title: string
  messages: Message[]
  created_at: string
  updated_at: string
}

export interface FAQHitPayload {
  hit: boolean
  answer: string
  sources?: Citation[]
  score: number
}
