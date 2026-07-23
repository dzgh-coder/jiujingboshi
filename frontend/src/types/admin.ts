export interface AdminUser {
  id: number
  username: string
  email: string
  role: 'admin' | 'editor'
  created_at: string
  last_login?: string
}

export interface ScrapeTask {
  id: string
  url: string
  status: 'pending' | 'running' | 'completed' | 'failed'
  title?: string
  summary?: string
  error_message?: string
  created_at: string
  updated_at: string
}

export interface AuditItem {
  id: number
  title: string
  content: string
  source_type: string
  contributor_name: string
  category: string
  alcohol_type: string
  auto_score: number
  auto_verdict: string
  status: string
  created_at: string
}

export interface AuditListResponse {
  items: AuditItem[]
  total: number
  page: number
  page_size: number
}

export interface AnalyticsOverview {
  total_documents: number
  total_chunks: number
  total_queries: number
  pending_reviews: number
  approved_documents: number
}

export interface QueryHeatmapItem {
  query: string
  count: number
}

export interface CoverageByAlcoholType {
  alcohol_type: string
  document_count: number
  chunk_count: number
}

export interface AnalyticsQueriesResponse {
  top_queries: QueryHeatmapItem[]
}

export interface AnalyticsCoverageResponse {
  coverage: CoverageByAlcoholType[]
}
