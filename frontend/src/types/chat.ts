export interface Citation {
  doc_title: string
  section: string
  summary: string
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
  type: 'faq_hit' | 'thinking' | 'token' | 'citation' | 'health_reminder' | 'done' | 'error'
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
  answer: string
  citations?: Citation[]
  confidence: number
}
