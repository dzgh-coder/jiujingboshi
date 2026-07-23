export interface KnowledgeEntry {
  id: number
  title: string
  content: string
  alcohol_type: string
  category: string
  tags: string[]
  source_type: string
  source: string
  status: 'pending' | 'approved' | 'rejected'
  contributor_name: string
  created_at: string
  updated_at: string
}

export interface KnowledgeCategory {
  id: number
  name: string
  description?: string
  parent_id?: number | null
  children?: KnowledgeCategory[]
}

export interface KnowledgeListResponse {
  items: KnowledgeEntry[]
  total: number
  page: number
  page_size: number
}

export interface KnowledgeTreeResponse {
  categories: KnowledgeCategory[]
}
