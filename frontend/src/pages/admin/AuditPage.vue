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
          <h1>审核队列</h1>
        </div>

        <!-- Filters -->
        <div class="toolbar">
          <select v-model="filterSourceType" class="filter-select" @change="handleFilter">
            <option value="">全部来源</option>
            <option value="user_contribution">用户贡献</option>
            <option value="web_scrape">网页抓取</option>
          </select>
          <button class="btn-refresh" @click="handleFilter">刷新</button>
        </div>

        <!-- Error -->
        <div v-if="adminStore.error" class="error-msg">{{ adminStore.error }}</div>

        <!-- Loading -->
        <div v-if="adminStore.loading && adminStore.auditItems.length === 0" class="loading">
          加载中...
        </div>

        <!-- Audit list -->
        <div v-else-if="adminStore.auditItems.length === 0" class="empty">
          暂无待审核条目
        </div>

        <div v-else class="audit-list">
          <div
            v-for="item in adminStore.auditItems"
            :key="item.id"
            class="audit-card"
          >
            <div class="audit-header">
              <h3 class="audit-title">{{ item.title }}</h3>
              <span class="audit-source">{{ item.source_type === 'user_contribution' ? '用户贡献' : '网页抓取' }}</span>
            </div>
            <div class="audit-meta">
              <span>贡献者: {{ item.contributor_name || '-' }}</span>
              <span class="meta-divider">|</span>
              <span>分类: {{ item.category || '-' }}</span>
              <span class="meta-divider">|</span>
              <span>自动评分: <strong>{{ item.auto_score?.toFixed(1) || '-' }}</strong></span>
              <span v-if="item.auto_verdict" class="meta-divider">|</span>
              <span v-if="item.auto_verdict">自动判定: {{ item.auto_verdict }}</span>
            </div>
            <div class="audit-content" v-html="renderContent(item.content)">
            </div>

            <!-- Edit inline -->
            <div v-if="editingId === item.id" class="audit-edit">
              <label>标题</label>
              <input v-model="editForm.title" class="edit-input" type="text" />
              <label>内容</label>
              <textarea v-model="editForm.content" class="edit-textarea" rows="6"></textarea>
              <div class="edit-actions">
                <button class="btn-cancel" @click="editingId = null">取消</button>
                <button class="btn-save" @click="handleSaveEdit(item.id)">保存修改</button>
              </div>
            </div>

            <!-- Actions -->
            <div class="audit-actions">
              <button class="action-btn action-btn--approve" @click="handleApprove(item.id)">
                通过
              </button>
              <button class="action-btn action-btn--edit" @click="openEdit(item)">
                修改后通过
              </button>
              <button class="action-btn action-btn--reject" @click="openReject(item.id)">
                驳回
              </button>
            </div>
          </div>
        </div>

        <!-- Pagination -->
        <Pagination
          v-if="totalPages > 1"
          :current-page="currentPage"
          :total-pages="totalPages"
          :total="adminStore.auditTotal"
          @change="handlePageChange"
        />

        <!-- Reject Modal -->
        <div v-if="rejectId !== null" class="modal-overlay" @click.self="rejectId = null">
          <div class="modal modal--small">
            <h3>驳回原因</h3>
            <textarea v-model="rejectReason" class="form-textarea" rows="4" placeholder="请输入驳回原因..."></textarea>
            <div class="modal-actions">
              <button class="btn-cancel" @click="rejectId = null">取消</button>
              <button class="btn-delete-confirm" :disabled="!rejectReason" @click="handleReject">确认驳回</button>
            </div>
          </div>
        </div>
      </main>
    </div>
  </div>
</template>

<script setup lang="ts">
import { ref, reactive, computed, onMounted } from 'vue'
import { useAdminStore } from '../../stores/adminStore'
import type { AuditItem } from '../../types/admin'
import { marked } from 'marked'
import NavBar from '../../components/common/NavBar.vue'
import Pagination from '../../components/common/Pagination.vue'

const adminStore = useAdminStore()

const currentPage = ref(1)
const filterSourceType = ref('')
const editingId = ref<number | null>(null)
const rejectId = ref<number | null>(null)
const rejectReason = ref('')

const editForm = reactive({
  title: '',
  content: '',
})

const totalPages = computed(() => Math.max(1, Math.ceil(adminStore.auditTotal / 20)))

async function fetchAudit() {
  await adminStore.fetchAudit({
    page: currentPage.value,
    source_type: filterSourceType.value || undefined,
  })
}

function handleFilter() {
  currentPage.value = 1
  fetchAudit()
}

function handlePageChange(page: number) {
  currentPage.value = page
  fetchAudit()
}

async function handleApprove(id: number) {
  await adminStore.approveAuditItem(id)
}

function openEdit(item: AuditItem) {
  editingId.value = item.id
  editForm.title = item.title
  editForm.content = item.content
}

async function handleSaveEdit(id: number) {
  await adminStore.editAuditItem(id, {
    title: editForm.title,
    content: editForm.content,
  })
  editingId.value = null
}

function openReject(id: number) {
  rejectId.value = id
  rejectReason.value = ''
}

async function handleReject() {
  if (rejectId.value === null || !rejectReason.value) return
  await adminStore.rejectAuditItem(rejectId.value, rejectReason.value)
  rejectId.value = null
  rejectReason.value = ''
}

function renderContent(content: string): string {
  if (!content) return ''
  return marked(content.slice(0, 300) + (content.length > 300 ? '...' : '')) as string
}

onMounted(() => {
  fetchAudit()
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

.toolbar {
  display: flex;
  gap: 8px;
  margin-bottom: 16px;
  align-items: center;
}

.filter-select {
  padding: 8px 12px;
  border: 1px solid #ddd;
  border-radius: 6px;
  font-size: 0.9rem;
  outline: none;
  background: #fff;
}

.btn-refresh {
  padding: 6px 14px;
  border: 1px solid #ddd;
  border-radius: 4px;
  background: #fff;
  cursor: pointer;
  font-size: 0.85rem;
}

.error-msg {
  background: #fdf2f2;
  color: #c0392b;
  padding: 8px 14px;
  border-radius: 6px;
  margin-bottom: 12px;
  font-size: 0.85rem;
}

.loading, .empty {
  text-align: center;
  padding: 40px;
  color: #888;
}

.audit-list {
  display: flex;
  flex-direction: column;
  gap: 12px;
}

.audit-card {
  background: #fff;
  border: 1px solid #e8dfd3;
  border-radius: 10px;
  padding: 18px 20px;
}

.audit-header {
  display: flex;
  align-items: center;
  justify-content: space-between;
  margin-bottom: 8px;
}

.audit-title {
  margin: 0;
  font-size: 1rem;
  color: #2C1810;
}

.audit-source {
  font-size: 0.75rem;
  background: #f0ebe3;
  padding: 2px 8px;
  border-radius: 10px;
  color: #888;
}

.audit-meta {
  font-size: 0.8rem;
  color: #888;
  margin-bottom: 12px;
  display: flex;
  gap: 4px;
  flex-wrap: wrap;
}

.meta-divider {
  margin: 0 4px;
}

.audit-content {
  font-size: 0.85rem;
  color: #555;
  line-height: 1.6;
  padding: 12px;
  background: #fafaf5;
  border-radius: 6px;
  margin-bottom: 12px;
  max-height: 150px;
  overflow-y: auto;
}

.audit-content :deep(p) {
  margin: 0 0 4px;
}

.audit-edit {
  margin-bottom: 12px;
  padding: 12px;
  background: #fafaf5;
  border-radius: 6px;
}

.audit-edit label {
  display: block;
  font-size: 0.8rem;
  font-weight: 600;
  color: #2C1810;
  margin-bottom: 4px;
  margin-top: 8px;
}

.edit-input, .edit-textarea {
  width: 100%;
  padding: 8px 12px;
  border: 1px solid #ddd;
  border-radius: 6px;
  font-size: 0.9rem;
  font-family: inherit;
  outline: none;
  box-sizing: border-box;
}

.edit-textarea {
  resize: vertical;
}

.edit-actions {
  display: flex;
  gap: 8px;
  margin-top: 10px;
  justify-content: flex-end;
}

.btn-save {
  padding: 6px 16px;
  background: #8B4513;
  color: #fff;
  border: none;
  border-radius: 6px;
  cursor: pointer;
  font-size: 0.85rem;
}

.btn-cancel {
  padding: 6px 16px;
  border: 1px solid #ddd;
  border-radius: 6px;
  background: #fff;
  cursor: pointer;
  font-size: 0.85rem;
}

.audit-actions {
  display: flex;
  gap: 8px;
}

.action-btn {
  flex: 1;
  padding: 8px;
  border: 1px solid #ddd;
  border-radius: 6px;
  cursor: pointer;
  font-size: 0.85rem;
  font-weight: 500;
  transition: all 0.15s;
}

.action-btn--approve {
  background: #d4edda;
  border-color: #c3e6cb;
  color: #155724;
}

.action-btn--approve:hover {
  background: #c3e6cb;
}

.action-btn--edit {
  background: #fff3cd;
  border-color: #ffeeba;
  color: #856404;
}

.action-btn--edit:hover {
  background: #ffeeba;
}

.action-btn--reject {
  background: #f8d7da;
  border-color: #f5c6cb;
  color: #721c24;
}

.action-btn--reject:hover {
  background: #f5c6cb;
}

/* Modal */
.modal-overlay {
  position: fixed;
  inset: 0;
  background: rgba(0, 0, 0, 0.3);
  display: flex;
  align-items: center;
  justify-content: center;
  z-index: 300;
}

.modal {
  background: #fff;
  border-radius: 12px;
  padding: 24px;
  width: 90%;
  max-width: 500px;
}

.modal--small {
  max-width: 400px;
}

.modal h3 {
  margin: 0 0 12px;
  font-size: 1rem;
  color: #2C1810;
}

.form-textarea {
  width: 100%;
  padding: 10px;
  border: 1px solid #ddd;
  border-radius: 6px;
  font-size: 0.9rem;
  font-family: inherit;
  outline: none;
  box-sizing: border-box;
  resize: vertical;
}

.modal-actions {
  display: flex;
  gap: 8px;
  justify-content: flex-end;
  margin-top: 16px;
}

.btn-delete-confirm {
  padding: 8px 16px;
  background: #c0392b;
  color: #fff;
  border: none;
  border-radius: 6px;
  cursor: pointer;
  font-size: 0.85rem;
}

.btn-delete-confirm:disabled {
  opacity: 0.5;
  cursor: not-allowed;
}
</style>
