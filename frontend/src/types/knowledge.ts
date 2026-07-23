export interface KnowledgeEntry {
  id: number
  title: string
  content: string
  category: string
  tags: string[]
  source?: string
  status: 'active' | 'archived' | 'draft'
  createdAt: string
  updatedAt: string
}

export interface KnowledgeCategory {
  id: number
  name: string
  description?: string
  parentId?: number
}
