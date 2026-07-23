import type { KnowledgeCategory, KnowledgeEntry, KnowledgeListResponse, KnowledgeTreeResponse } from '../types/knowledge'
import apiClient from './client'

// --- Knowledge APIs for contribute page ---

export async function getKnowledgeTree(): Promise<KnowledgeCategory[]> {
  const response = await apiClient.get<KnowledgeTreeResponse>('/knowledge/tree')
  return response.data.categories
}

// --- Knowledge list (public) ---

export async function getKnowledgeList(params: {
  page?: number
  page_size?: number
  category?: string
  search?: string
}): Promise<KnowledgeListResponse> {
  const response = await apiClient.get<KnowledgeListResponse>('/knowledge/list', { params })
  return response.data
}

export async function getKnowledgeEntry(id: number): Promise<KnowledgeEntry> {
  const response = await apiClient.get<KnowledgeEntry>(`/knowledge/${id}`)
  return response.data
}
