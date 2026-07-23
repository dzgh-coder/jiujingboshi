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
          <h1>网页抓取</h1>
        </div>

        <!-- URL input -->
        <div class="scrape-form">
          <input
            v-model="urlInput"
            type="url"
            class="url-input"
            placeholder="输入要抓取的网页URL..."
            @keydown.enter="handleSubmit"
          />
          <button class="btn-submit" :disabled="!urlInput || submitting" @click="handleSubmit">
            {{ submitting ? '提交中...' : '开始抓取' }}
          </button>
        </div>

        <!-- Error -->
        <div v-if="adminStore.error" class="error-msg">{{ adminStore.error }}</div>

        <!-- Auto refresh -->
        <div class="auto-refresh">
          <label>
            <input v-model="autoRefresh" type="checkbox" />
            自动刷新 (15秒)
          </label>
          <button class="btn-refresh" @click="adminStore.fetchScrapeTasks()">手动刷新</button>
        </div>

        <!-- Task list -->
        <div v-if="adminStore.loading && adminStore.scrapeTasks.length === 0" class="loading">
          加载中...
        </div>

        <div v-else-if="adminStore.scrapeTasks.length === 0" class="empty">
          暂无抓取任务
        </div>

        <div v-else class="task-list">
          <div
            v-for="task in adminStore.scrapeTasks"
            :key="task.id"
            class="task-card"
          >
            <div class="task-header">
              <span class="task-url">{{ task.title || task.url }}</span>
              <StatusBadge :status="task.status" />
            </div>
            <div v-if="task.url" class="task-meta">
              <a :href="task.url" target="_blank" rel="noopener">{{ task.url }}</a>
            </div>
            <div v-if="task.error_message" class="task-error">
              {{ task.error_message }}
            </div>
            <div v-if="task.status === 'completed' && task.summary" class="task-summary">
              <strong>结果摘要:</strong>
              <p>{{ task.summary }}</p>
            </div>
            <div class="task-time">
              {{ formatDate(task.created_at) }}
            </div>
          </div>
        </div>
      </main>
    </div>
  </div>
</template>

<script setup lang="ts">
import { ref, watch, onMounted, onUnmounted } from 'vue'
import { useAdminStore } from '../../stores/adminStore'
import NavBar from '../../components/common/NavBar.vue'
import StatusBadge from '../../components/common/StatusBadge.vue'

const adminStore = useAdminStore()

const urlInput = ref('')
const submitting = ref(false)
const autoRefresh = ref(false)

let refreshInterval: ReturnType<typeof setInterval> | null = null

async function handleSubmit() {
  if (!urlInput.value) return
  submitting.value = true
  try {
    await adminStore.createScrapeTask(urlInput.value)
    urlInput.value = ''
  } finally {
    submitting.value = false
  }
}

function formatDate(dateStr: string): string {
  if (!dateStr) return '-'
  const d = new Date(dateStr)
  return d.toLocaleString('zh-CN')
}

watch(autoRefresh, (val) => {
  if (val) {
    refreshInterval = setInterval(() => {
      adminStore.fetchScrapeTasks()
    }, 15000)
  } else {
    if (refreshInterval) {
      clearInterval(refreshInterval)
      refreshInterval = null
    }
  }
})

onMounted(() => {
  adminStore.fetchScrapeTasks()
})

onUnmounted(() => {
  if (refreshInterval) clearInterval(refreshInterval)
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
  margin: 0 0 16px;
  font-size: 1.3rem;
  color: #2C1810;
}

.scrape-form {
  display: flex;
  gap: 8px;
  margin-bottom: 16px;
}

.url-input {
  flex: 1;
  padding: 10px 14px;
  border: 1px solid #ddd;
  border-radius: 8px;
  font-size: 0.9rem;
  outline: none;
}

.url-input:focus {
  border-color: #D4A574;
}

.btn-submit {
  padding: 10px 24px;
  background: #8B4513;
  color: #fff;
  border: none;
  border-radius: 8px;
  cursor: pointer;
  font-size: 0.9rem;
  white-space: nowrap;
}

.btn-submit:disabled {
  opacity: 0.5;
  cursor: not-allowed;
}

.error-msg {
  background: #fdf2f2;
  color: #c0392b;
  padding: 8px 14px;
  border-radius: 6px;
  margin-bottom: 12px;
  font-size: 0.85rem;
}

.auto-refresh {
  display: flex;
  align-items: center;
  gap: 12px;
  margin-bottom: 16px;
  font-size: 0.85rem;
  color: #888;
}

.btn-refresh {
  padding: 4px 12px;
  border: 1px solid #ddd;
  border-radius: 4px;
  background: #fff;
  cursor: pointer;
  font-size: 0.85rem;
}

.loading, .empty {
  text-align: center;
  padding: 40px;
  color: #888;
}

.task-list {
  display: flex;
  flex-direction: column;
  gap: 12px;
}

.task-card {
  background: #fff;
  border: 1px solid #e8dfd3;
  border-radius: 8px;
  padding: 14px 18px;
}

.task-header {
  display: flex;
  align-items: center;
  justify-content: space-between;
  margin-bottom: 6px;
}

.task-url {
  font-weight: 600;
  color: #2C1810;
  font-size: 0.9rem;
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
  max-width: 70%;
}

.task-meta {
  font-size: 0.8rem;
  color: #888;
  margin-bottom: 6px;
}

.task-meta a {
  color: #8B4513;
}

.task-error {
  font-size: 0.85rem;
  color: #c0392b;
  background: #fdf2f2;
  padding: 8px;
  border-radius: 4px;
  margin: 6px 0;
}

.task-summary {
  font-size: 0.85rem;
  color: #555;
  margin: 6px 0;
  padding: 8px;
  background: #fafaf5;
  border-radius: 4px;
}

.task-summary p {
  margin: 4px 0 0;
}

.task-time {
  font-size: 0.75rem;
  color: #aaa;
  margin-top: 8px;
}
</style>
