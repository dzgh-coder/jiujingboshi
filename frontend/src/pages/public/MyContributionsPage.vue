<template>
  <div class="my-contributions-page">
    <NavBar />
    <div class="page-content">
      <h1 class="page-title">我的贡献</h1>

      <div class="filter-bar">
        <button
          v-for="f in filters"
          :key="f.value"
          class="filter-btn"
          :class="{ 'filter-btn--active': currentFilter === f.value }"
          @click="currentFilter = f.value; fetchContributions()"
        >
          {{ f.label }}
        </button>
      </div>

      <div v-if="loading" class="loading-state">加载中...</div>

      <template v-else-if="contributions.length > 0">
        <div class="contribution-list">
          <div
            v-for="contribution in contributions"
            :key="contribution.id"
            class="contribution-card"
          >
            <div class="card-header">
              <h3 class="card-title">{{ contribution.title }}</h3>
              <StatusBadge :status="contribution.status" />
            </div>
            <div class="card-meta">
              <span class="meta-label">分类:</span>
              <span>{{ contribution.category || '-' }}</span>
              <span class="meta-divider">|</span>
              <span class="meta-label">提交时间:</span>
              <span>{{ formatDate(contribution.created_at) }}</span>
            </div>
            <div class="card-content">
              {{ truncateContent(contribution.content) }}
            </div>
            <div
              v-if="contribution.status === 'rejected' && contribution.reject_reason"
              class="card-reject-reason"
            >
              <span class="reject-label">驳回原因:</span>
              <p>{{ contribution.reject_reason }}</p>
            </div>
            <div v-if="contribution.review_note" class="card-review-note">
              <span class="review-label">审核备注:</span>
              <p>{{ contribution.review_note }}</p>
            </div>
          </div>
        </div>
        <Pagination
          :current-page="currentPage"
          :total-pages="totalPages"
          :total="totalItems"
          @change="handlePageChange"
        />
      </template>

      <div v-else class="empty-state">
        <span class="empty-icon">📋</span>
        <p>暂无贡献记录</p>
        <router-link to="/contribute" class="empty-link">去贡献知识</router-link>
      </div>
    </div>
  </div>
</template>

<script setup lang="ts">
import { ref, onMounted } from 'vue'
import { getMyContributions } from '../../api/contribution'
import type { Contribution } from '../../types/contribution'
import NavBar from '../../components/common/NavBar.vue'
import StatusBadge from '../../components/common/StatusBadge.vue'
import Pagination from '../../components/common/Pagination.vue'

const loading = ref(false)
const contributions = ref<Contribution[]>([])
const currentPage = ref(1)
const totalPages = ref(1)
const totalItems = ref(0)
const currentFilter = ref('')

const filters = [
  { label: '全部', value: '' },
  { label: '审核中', value: 'pending' },
  { label: '已通过', value: 'approved' },
  { label: '已驳回', value: 'rejected' },
]

async function fetchContributions() {
  loading.value = true
  try {
    const data = await getMyContributions({
      page: currentPage.value,
      page_size: 10,
      status: currentFilter.value || undefined,
    })
    contributions.value = data.items
    totalItems.value = data.total
    totalPages.value = Math.ceil(data.total / data.page_size)
  } catch {
    contributions.value = []
  } finally {
    loading.value = false
  }
}

function handlePageChange(page: number) {
  currentPage.value = page
  fetchContributions()
}

function formatDate(dateStr: string): string {
  if (!dateStr) return '-'
  const d = new Date(dateStr)
  return d.toLocaleDateString('zh-CN', { year: 'numeric', month: '2-digit', day: '2-digit' })
}

function truncateContent(content: string): string {
  if (!content) return ''
  return content.length > 200 ? content.slice(0, 200) + '...' : content
}

onMounted(() => {
  fetchContributions()
})
</script>

<style scoped>
.my-contributions-page {
  min-height: 100vh;
  background: #fafaf5;
}

.page-content {
  max-width: 800px;
  margin: 0 auto;
  padding: 32px 20px;
}

.page-title {
  font-size: 1.5rem;
  color: #2C1810;
  margin: 0 0 16px;
}

.filter-bar {
  display: flex;
  gap: 8px;
  margin-bottom: 20px;
}

.filter-btn {
  padding: 6px 16px;
  border: 1px solid #e8dfd3;
  border-radius: 20px;
  background: #fff;
  color: #2C1810;
  cursor: pointer;
  font-size: 0.85rem;
  transition: all 0.2s;
}

.filter-btn:hover {
  border-color: #D4A574;
}

.filter-btn--active {
  background: #8B4513;
  color: #fff;
  border-color: #8B4513;
}

.loading-state {
  text-align: center;
  padding: 40px;
  color: #888;
}

.contribution-list {
  display: flex;
  flex-direction: column;
  gap: 12px;
}

.contribution-card {
  background: #fff;
  border: 1px solid #e8dfd3;
  border-radius: 10px;
  padding: 16px 20px;
}

.card-header {
  display: flex;
  align-items: center;
  justify-content: space-between;
  margin-bottom: 8px;
}

.card-title {
  margin: 0;
  font-size: 1rem;
  color: #2C1810;
}

.card-meta {
  font-size: 0.8rem;
  color: #888;
  margin-bottom: 8px;
  display: flex;
  gap: 4px;
  align-items: center;
}

.meta-label {
  color: #aaa;
}

.meta-divider {
  margin: 0 4px;
}

.card-content {
  font-size: 0.9rem;
  color: #555;
  line-height: 1.6;
}

.card-reject-reason, .card-review-note {
  margin-top: 12px;
  padding: 10px 14px;
  border-radius: 6px;
  font-size: 0.85rem;
}

.card-reject-reason {
  background: #fdf2f2;
  border: 1px solid #f5c6cb;
}

.card-reject-reason .reject-label {
  font-weight: 600;
  color: #721c24;
}

.card-reject-reason p {
  margin: 4px 0 0;
  color: #a71d2a;
}

.card-review-note {
  background: #f0f8ff;
  border: 1px solid #b8daff;
}

.card-review-note .review-label {
  font-weight: 600;
  color: #0c5460;
}

.card-review-note p {
  margin: 4px 0 0;
  color: #0c5460;
}

.empty-state {
  text-align: center;
  padding: 60px 20px;
  color: #888;
}

.empty-icon {
  font-size: 3rem;
  display: block;
  margin-bottom: 12px;
}

.empty-link {
  color: #8B4513;
  text-decoration: none;
  font-weight: 600;
}

.empty-link:hover {
  text-decoration: underline;
}
</style>
