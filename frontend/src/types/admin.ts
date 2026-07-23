export interface AdminUser {
  id: number
  username: string
  email: string
  role: 'admin' | 'editor'
  createdAt: string
  lastLogin?: string
}

export interface AuditLog {
  id: number
  action: string
  entityType: string
  entityId: number
  userId: number
  userName: string
  details: Record<string, unknown>
  createdAt: string
}

export interface AnalyticsSummary {
  totalUsers: number
  totalContributions: number
  totalKnowledgeEntries: number
  totalQueries: number
  periodStart: string
  periodEnd: string
}
