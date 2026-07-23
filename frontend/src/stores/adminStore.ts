import { defineStore } from 'pinia'
import { ref } from 'vue'
import type {
  AuditItem,
  ScrapeTask,
  AnalyticsOverview,
  QueryHeatmapItem,
  CoverageByAlcoholType,
} from '../types/admin'
import type { KnowledgeEntry } from '../types/knowledge'
import {
  getAdminKnowledgeList,
  updateKnowledgeEntry,
  deleteKnowledgeEntry,
  getAuditList,
  approveAudit,
  rejectAudit,
  editAudit,
  submitScrapeTask,
  getScrapeTasks,
  getAnalyticsOverview,
  getTopQueries,
  getCoverageStats,
} from '../api/admin'

export const useAdminStore = defineStore('admin', () => {
  const loading = ref(false)
  const error = ref<string | null>(null)

  // Knowledge
  const knowledgeEntries = ref<KnowledgeEntry[]>([])
  const knowledgeTotal = ref(0)
  const knowledgePage = ref(1)
  const knowledgePageSize = ref(20)

  // Audit
  const auditItems = ref<AuditItem[]>([])
  const auditTotal = ref(0)
  const auditPage = ref(1)

  // Scrape
  const scrapeTasks = ref<ScrapeTask[]>([])

  // Analytics
  const overview = ref<AnalyticsOverview | null>(null)
  const topQueries = ref<QueryHeatmapItem[]>([])
  const coverage = ref<CoverageByAlcoholType[]>([])

  function setLoading(val: boolean) {
    loading.value = val
  }

  function setError(msg: string | null) {
    error.value = msg
  }

  async function fetchKnowledge(params?: { page?: number; search?: string; category?: string; status?: string; alcohol_type?: string }) {
    setLoading(true)
    setError(null)
    try {
      const data = await getAdminKnowledgeList({
        page: params?.page || knowledgePage.value,
        page_size: knowledgePageSize.value,
        search: params?.search,
        category: params?.category,
        status: params?.status,
        alcohol_type: params?.alcohol_type,
      })
      knowledgeEntries.value = data.items
      knowledgeTotal.value = data.total
      knowledgePage.value = data.page
    } catch (err) {
      setError(err instanceof Error ? err.message : '获取知识列表失败')
    } finally {
      setLoading(false)
    }
  }

  async function updateKnowledge(id: number, data: Partial<KnowledgeEntry>) {
    setLoading(true)
    setError(null)
    try {
      await updateKnowledgeEntry(id, data)
      await fetchKnowledge()
    } catch (err) {
      setError(err instanceof Error ? err.message : '更新知识条目失败')
    } finally {
      setLoading(false)
    }
  }

  async function deleteKnowledge(id: number) {
    setLoading(true)
    setError(null)
    try {
      await deleteKnowledgeEntry(id)
      knowledgeEntries.value = knowledgeEntries.value.filter((e: KnowledgeEntry) => e.id !== id)
      knowledgeTotal.value--
    } catch (err) {
      setError(err instanceof Error ? err.message : '删除知识条目失败')
    } finally {
      setLoading(false)
    }
  }

  // Audit actions
  async function fetchAudit(params?: { page?: number; source_type?: string; status?: string }) {
    setLoading(true)
    setError(null)
    try {
      const data = await getAuditList({
        page: params?.page || auditPage.value,
        page_size: 20,
        source_type: params?.source_type,
        status: params?.status,
      })
      auditItems.value = data.items
      auditTotal.value = data.total
      auditPage.value = data.page
    } catch (err) {
      setError(err instanceof Error ? err.message : '获取审核列表失败')
    } finally {
      setLoading(false)
    }
  }

  async function approveAuditItem(id: number) {
    setLoading(true)
    setError(null)
    try {
      await approveAudit(id)
      auditItems.value = auditItems.value.filter(item => item.id !== id)
      auditTotal.value--
    } catch (err) {
      setError(err instanceof Error ? err.message : '审核通过失败')
    } finally {
      setLoading(false)
    }
  }

  async function rejectAuditItem(id: number, reason: string) {
    setLoading(true)
    setError(null)
    try {
      await rejectAudit(id, reason)
      auditItems.value = auditItems.value.filter(item => item.id !== id)
      auditTotal.value--
    } catch (err) {
      setError(err instanceof Error ? err.message : '驳回失败')
    } finally {
      setLoading(false)
    }
  }

  async function editAuditItem(id: number, data: { title?: string; content?: string }) {
    setLoading(true)
    setError(null)
    try {
      await editAudit(id, data)
    } catch (err) {
      setError(err instanceof Error ? err.message : '编辑失败')
    } finally {
      setLoading(false)
    }
  }

  // Scrape actions
  async function createScrapeTask(url: string) {
    setLoading(true)
    setError(null)
    try {
      const task = await submitScrapeTask(url)
      scrapeTasks.value.unshift(task)
      return task
    } catch (err) {
      setError(err instanceof Error ? err.message : '创建抓取任务失败')
      return null
    } finally {
      setLoading(false)
    }
  }

  async function fetchScrapeTasks() {
    setLoading(true)
    setError(null)
    try {
      scrapeTasks.value = await getScrapeTasks()
    } catch (err) {
      setError(err instanceof Error ? err.message : '获取抓取任务失败')
    } finally {
      setLoading(false)
    }
  }

  // Analytics
  async function fetchOverview() {
    setLoading(true)
    setError(null)
    try {
      overview.value = await getAnalyticsOverview()
    } catch (err) {
      setError(err instanceof Error ? err.message : '获取概览失败')
    } finally {
      setLoading(false)
    }
  }

  async function fetchTopQueries() {
    setLoading(true)
    setError(null)
    try {
      topQueries.value = await getTopQueries()
    } catch (err) {
      setError(err instanceof Error ? err.message : '获取热门查询失败')
    } finally {
      setLoading(false)
    }
  }

  async function fetchCoverage() {
    setLoading(true)
    setError(null)
    try {
      coverage.value = await getCoverageStats()
    } catch (err) {
      setError(err instanceof Error ? err.message : '获取覆盖率数据失败')
    } finally {
      setLoading(false)
    }
  }

  async function fetchAllAnalytics() {
    await Promise.all([fetchOverview(), fetchTopQueries(), fetchCoverage()])
  }

  return {
    loading,
    error,
    knowledgeEntries,
    knowledgeTotal,
    knowledgePage,
    knowledgePageSize,
    auditItems,
    auditTotal,
    auditPage,
    scrapeTasks,
    overview,
    topQueries,
    coverage,
    setLoading,
    setError,
    fetchKnowledge,
    updateKnowledge,
    deleteKnowledge,
    fetchAudit,
    approveAuditItem,
    rejectAuditItem,
    editAuditItem,
    createScrapeTask,
    fetchScrapeTasks,
    fetchOverview,
    fetchTopQueries,
    fetchCoverage,
    fetchAllAnalytics,
  }
})
