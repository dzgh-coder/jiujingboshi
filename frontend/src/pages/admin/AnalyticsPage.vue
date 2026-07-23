<template>
  <div class="admin-page">
    <NavBar />
    <div class="admin-layout">
      <aside class="admin-sidebar">
        <router-link to="/admin/knowledge" class="sidebar-link" active-class="sidebar-link--active">知识库管理</router-link>
        <router-link to="/admin/scrape" class="sidebar-link" active-class="sidebar-link--active">网页抓取</router-link>
        <router-link to="/admin/audit" class="sidebar-link" active-class="sidebar-link--active">审核队列</router-link>
        <router-link to="/admin/analytics" class="sidebar-link" active-class="sidebar-link--active">统计分析</router-link>
        <router-link to="/admin/agents" class="sidebar-link" active-class="sidebar-link--active">Agent 管理</router-link>
        <router-link to="/chat" class="sidebar-link sidebar-link--back">返回问答</router-link>
      </aside>
      <main class="admin-main">
        <div class="page-header">
          <h1>统计分析</h1>
        </div>

        <!-- Loading -->
        <div v-if="adminStore.loading && !adminStore.overview" class="loading">
          加载中...
        </div>

        <template v-else>
          <!-- Overview Cards -->
          <div class="overview-cards">
            <div class="overview-card">
              <div class="card-value">{{ adminStore.overview?.total_documents || 0 }}</div>
              <div class="card-label">文档总数</div>
            </div>
            <div class="overview-card">
              <div class="card-value">{{ adminStore.overview?.total_chunks || 0 }}</div>
              <div class="card-label">总 Chunk 数</div>
            </div>
            <div class="overview-card">
              <div class="card-value">{{ adminStore.overview?.total_queries || 0 }}</div>
              <div class="card-label">总查询数</div>
            </div>
            <div class="overview-card">
              <div class="card-value">{{ adminStore.overview?.pending_reviews || 0 }}</div>
              <div class="card-label">待审核</div>
            </div>
          </div>

          <div class="analytics-grid">
            <!-- Top Queries -->
            <div class="analytics-section">
              <h2>查询热榜 Top 10</h2>
              <div v-if="adminStore.topQueries.length === 0" class="empty-small">
                暂无数据
              </div>
              <ol class="query-list">
                <li
                  v-for="(item, idx) in adminStore.topQueries"
                  :key="idx"
                  class="query-item"
                >
                  <span class="query-rank" :class="{ 'query-rank--top': idx < 3 }">{{ idx + 1 }}</span>
                  <span class="query-text">{{ item.query }}</span>
                  <span class="query-count">{{ item.count }} 次</span>
                </li>
              </ol>
            </div>

            <!-- Coverage by alcohol type -->
            <div class="analytics-section">
              <h2>知识覆盖分布</h2>
              <div v-if="adminStore.coverage.length === 0" class="empty-small">
                暂无数据
              </div>
              <div class="coverage-list">
                <div
                  v-for="item in adminStore.coverage"
                  :key="item.alcohol_type"
                  class="coverage-item"
                >
                  <div class="coverage-header">
                    <span class="coverage-type">{{ item.alcohol_type }}</span>
                    <span class="coverage-count">{{ item.document_count }} 篇</span>
                  </div>
                  <div class="coverage-bar">
                    <div
                      class="coverage-bar-fill"
                      :style="{ width: barWidth(item.document_count) + '%' }"
                    ></div>
                  </div>
                </div>
              </div>
            </div>
          </div>
        </template>
      </main>
    </div>
  </div>
</template>

<script setup lang="ts">
import { computed, onMounted } from 'vue'
import { useAdminStore } from '../../stores/adminStore'
import NavBar from '../../components/common/NavBar.vue'

const adminStore = useAdminStore()

const maxDocs = computed(() => {
  if (adminStore.coverage.length === 0) return 1
  return Math.max(...adminStore.coverage.map(c => c.document_count), 1)
})

function barWidth(count: number): number {
  return Math.round((count / maxDocs.value) * 100)
}

onMounted(() => {
  adminStore.fetchAllAnalytics()
})
</script>

<style scoped>
.admin-page {
  min-height: 100vh;
  background: #fafaf5;
}

.admin-layout {
  display: flex;
}

.admin-sidebar {
  width: 200px;
  background: #fff;
  border-right: 1px solid #e8dfd3;
  padding: 16px 0;
  min-height: calc(100vh - 56px);
  display: flex;
  flex-direction: column;
  gap: 2px;
}

.sidebar-link {
  padding: 10px 20px;
  text-decoration: none;
  color: #2C1810;
  font-size: 0.9rem;
  transition: all 0.15s;
  border-left: 3px solid transparent;
}

.sidebar-link:hover {
  background: #f5f0ea;
}

.sidebar-link--active {
  background: rgba(139, 69, 19, 0.08);
  border-left-color: #8B4513;
  color: #8B4513;
  font-weight: 600;
}

.sidebar-link--back {
  margin-top: auto;
  color: #888;
  font-size: 0.85rem;
}

.admin-main {
  flex: 1;
  padding: 24px;
  overflow-x: auto;
}

.page-header h1 {
  margin: 0 0 20px;
  font-size: 1.3rem;
  color: #2C1810;
}

.loading {
  text-align: center;
  padding: 40px;
  color: #888;
}

/* Overview cards */
.overview-cards {
  display: grid;
  grid-template-columns: repeat(auto-fill, minmax(180px, 1fr));
  gap: 16px;
  margin-bottom: 24px;
}

.overview-card {
  background: #fff;
  border: 1px solid #e8dfd3;
  border-radius: 12px;
  padding: 20px;
  text-align: center;
}

.card-value {
  font-size: 2rem;
  font-weight: 700;
  color: #722F37;
  line-height: 1.2;
}

.card-label {
  font-size: 0.85rem;
  color: #888;
  margin-top: 4px;
}

/* Analytics grid */
.analytics-grid {
  display: grid;
  grid-template-columns: 1fr 1fr;
  gap: 20px;
}

@media (max-width: 900px) {
  .analytics-grid {
    grid-template-columns: 1fr;
  }
}

.analytics-section {
  background: #fff;
  border: 1px solid #e8dfd3;
  border-radius: 12px;
  padding: 20px;
}

.analytics-section h2 {
  margin: 0 0 16px;
  font-size: 1rem;
  color: #2C1810;
}

.empty-small {
  text-align: center;
  color: #aaa;
  padding: 20px;
  font-size: 0.85rem;
}

/* Query list */
.query-list {
  list-style: none;
  padding: 0;
  margin: 0;
  max-height: 400px;
  overflow-y: auto;
}

.query-item {
  display: flex;
  align-items: center;
  gap: 10px;
  padding: 8px 0;
  border-bottom: 1px solid #f0ebe3;
  font-size: 0.85rem;
}

.query-item:last-child {
  border-bottom: none;
}

.query-rank {
  width: 24px;
  height: 24px;
  border-radius: 50%;
  background: #eee;
  display: flex;
  align-items: center;
  justify-content: center;
  font-weight: 600;
  font-size: 0.75rem;
  color: #888;
  flex-shrink: 0;
}

.query-rank--top {
  background: linear-gradient(135deg, #722F37, #8B4513);
  color: #fff;
}

.query-text {
  flex: 1;
  color: #2C1810;
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}

.query-count {
  color: #888;
  font-size: 0.8rem;
  flex-shrink: 0;
}

/* Coverage list */
.coverage-list {
  display: flex;
  flex-direction: column;
  gap: 14px;
}

.coverage-item {
  display: flex;
  flex-direction: column;
  gap: 4px;
}

.coverage-header {
  display: flex;
  justify-content: space-between;
  font-size: 0.85rem;
}

.coverage-type {
  color: #2C1810;
  font-weight: 500;
}

.coverage-count {
  color: #888;
}

.coverage-bar {
  height: 8px;
  background: #f0ebe3;
  border-radius: 4px;
  overflow: hidden;
}

.coverage-bar-fill {
  height: 100%;
  background: linear-gradient(90deg, #D4A574, #8B4513);
  border-radius: 4px;
  transition: width 0.5s ease;
  min-width: 4px;
}
</style>
