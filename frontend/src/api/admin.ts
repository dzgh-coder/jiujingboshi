import apiClient from './client'
import type {
  AuditListResponse,
  ScrapeTask,
  AnalyticsOverview,
  QueryHeatmapItem,
  CoverageByAlcoholType,
} from '../types/admin'
import type { KnowledgeEntry, KnowledgeListResponse } from '../types/knowledge'

// --- Knowledge Management ---

export async function getAdminKnowledgeList(params: {
  page?: number
  page_size?: number
  search?: string
  category?: string
  status?: string
  alcohol_type?: string
}): Promise<KnowledgeListResponse> {
  const response = await apiClient.get('/admin/knowledge/list', { params })
  return response.data
}

export async function updateKnowledgeEntry(id: number, data: Partial<KnowledgeEntry>): Promise<KnowledgeEntry> {
  const response = await apiClient.put(`/admin/knowledge/${id}`, data)
  return response.data
}

export async function deleteKnowledgeEntry(id: number): Promise<void> {
  await apiClient.delete(`/admin/knowledge/${id}`)
}

// --- Audit ---

export async function getAuditList(params: {
  page?: number
  page_size?: number
  source_type?: string
  status?: string
}): Promise<AuditListResponse> {
  const response = await apiClient.get('/admin/audit/list', { params })
  return response.data
}

export async function approveAudit(id: number): Promise<void> {
  await apiClient.post(`/admin/audit/${id}/approve`)
}

export async function rejectAudit(id: number, reason: string): Promise<void> {
  await apiClient.post(`/admin/audit/${id}/reject`, { reason })
}

export async function editAudit(id: number, data: { title?: string; content?: string }): Promise<void> {
  await apiClient.put(`/admin/audit/${id}/edit`, data)
}

// --- Scrape ---

export async function submitScrapeTask(url: string): Promise<ScrapeTask> {
  const response = await apiClient.post('/admin/scrape', { url })
  return response.data
}

export async function getScrapeTasks(): Promise<ScrapeTask[]> {
  const response = await apiClient.get('/admin/scrape/tasks')
  return response.data
}

export async function getScrapeTask(id: string): Promise<ScrapeTask> {
  const response = await apiClient.get(`/admin/scrape/tasks/${id}`)
  return response.data
}

// --- Analytics ---

export async function getAnalyticsOverview(): Promise<AnalyticsOverview> {
  const response = await apiClient.get('/admin/analytics/overview')
  return response.data
}

export async function getTopQueries(): Promise<QueryHeatmapItem[]> {
  const response = await apiClient.get('/admin/analytics/queries')
  return response.data.top_queries || response.data
}

export async function getCoverageStats(): Promise<CoverageByAlcoholType[]> {
  const response = await apiClient.get('/admin/analytics/coverage')
  return response.data.coverage || response.data
}
