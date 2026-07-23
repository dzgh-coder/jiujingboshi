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
          <h1>知识库管理</h1>
        </div>

        <!-- Search and filters -->
        <div class="toolbar">
          <input
            v-model="searchQuery"
            type="text"
            class="search-input"
            placeholder="搜索知识条目标题..."
            @keydown.enter="handleSearch"
          />
          <select v-model="filterCategory" class="filter-select" @change="handleSearch">
            <option value="">全部分类</option>
            <option value="白酒">白酒</option>
            <option value="黄酒">黄酒</option>
            <option value="葡萄酒">葡萄酒</option>
            <option value="啤酒">啤酒</option>
            <option value="烈性酒">烈性酒</option>
          </select>
          <select v-model="filterStatus" class="filter-select" @change="handleSearch">
            <option value="">全部状态</option>
            <option value="approved">已通过</option>
            <option value="pending">审核中</option>
            <option value="rejected">已驳回</option>
          </select>
          <button class="btn-search" @click="handleSearch">搜索</button>
        </div>

        <!-- Error -->
        <div v-if="adminStore.error" class="error-msg">{{ adminStore.error }}</div>

        <!-- Loading -->
        <div v-if="adminStore.loading" class="loading">加载中...</div>

        <!-- Table -->
        <table v-else-if="adminStore.knowledgeEntries.length > 0" class="data-table">
          <thead>
            <tr>
              <th>标题</th>
              <th>酒类</th>
              <th>分类</th>
              <th>来源</th>
              <th>状态</th>
              <th>创建时间</th>
              <th>操作</th>
            </tr>
          </thead>
          <tbody>
            <tr v-for="entry in adminStore.knowledgeEntries" :key="entry.id">
              <td class="cell-title">{{ entry.title }}</td>
              <td>{{ entry.alcohol_type || '-' }}</td>
              <td>{{ entry.category || '-' }}</td>
              <td>{{ entry.source_type || '-' }}</td>
              <td><StatusBadge :status="entry.status" /></td>
              <td class="cell-date">{{ formatDate(entry.created_at) }}</td>
              <td class="cell-actions">
                <button class="action-btn action-btn--edit" @click="openEdit(entry)">编辑</button>
                <button class="action-btn action-btn--delete" @click="confirmDelete(entry)">删除</button>
              </td>
            </tr>
          </tbody>
        </table>

        <div v-else class="empty">暂无知识条目</div>

        <!-- Pagination -->
        <Pagination
          v-if="totalPages > 1"
          :current-page="currentPage"
          :total-pages="totalPages"
          :total="adminStore.knowledgeTotal"
          @change="handlePageChange"
        />

        <!-- Edit Modal -->
        <div v-if="editingEntry" class="modal-overlay" @click.self="editingEntry = null">
          <div class="modal">
            <h2>编辑知识条目</h2>
            <div class="form-group">
              <label>标题</label>
              <input v-model="editForm.title" class="form-input" type="text" />
            </div>
            <div class="form-group">
              <label>内容</label>
              <textarea v-model="editForm.content" class="form-textarea" rows="8"></textarea>
            </div>
            <div class="form-group">
              <label>分类</label>
              <input v-model="editForm.category" class="form-input" type="text" />
            </div>
            <div class="modal-actions">
              <button class="btn-cancel" @click="editingEntry = null">取消</button>
              <button class="btn-submit" :disabled="saving" @click="handleSave">保存</button>
            </div>
          </div>
        </div>

        <!-- Delete Confirm -->
        <div v-if="deletingEntry" class="modal-overlay" @click.self="deletingEntry = null">
          <div class="modal modal--small">
            <p>确定要删除 "{{ deletingEntry.title }}" 吗？此操作不可撤销。</p>
            <div class="modal-actions">
              <button class="btn-cancel" @click="deletingEntry = null">取消</button>
              <button class="btn-delete-confirm" :disabled="saving" @click="handleDelete">确认删除</button>
            </div>
          </div>
        </div>
      </main>
    </div>
  </div>
</template>

<script setup lang="ts">
import { ref, computed, reactive, onMounted } from 'vue'
import { useAdminStore } from '../../stores/adminStore'
import type { KnowledgeEntry } from '../../types/knowledge'
import NavBar from '../../components/common/NavBar.vue'
import StatusBadge from '../../components/common/StatusBadge.vue'
import Pagination from '../../components/common/Pagination.vue'

const adminStore = useAdminStore()

const searchQuery = ref('')
const filterCategory = ref('')
const filterStatus = ref('')
const currentPage = ref(1)

const editingEntry = ref<KnowledgeEntry | null>(null)
const deletingEntry = ref<KnowledgeEntry | null>(null)
const saving = ref(false)

const editForm = reactive({
  title: '',
  content: '',
  category: '',
})

const totalPages = computed(() => Math.max(1, Math.ceil(adminStore.knowledgeTotal / adminStore.knowledgePageSize)))

async function fetchData() {
  await adminStore.fetchKnowledge({
    page: currentPage.value,
    search: searchQuery.value || undefined,
    category: filterCategory.value || undefined,
    status: filterStatus.value || undefined,
  })
}

function handleSearch() {
  currentPage.value = 1
  fetchData()
}

function handlePageChange(page: number) {
  currentPage.value = page
  fetchData()
}

function openEdit(entry: KnowledgeEntry) {
  editingEntry.value = entry
  editForm.title = entry.title
  editForm.content = entry.content
  editForm.category = entry.category || ''
}

async function handleSave() {
  if (!editingEntry.value || !editForm.title) return
  saving.value = true
  try {
    await adminStore.updateKnowledge(editingEntry.value.id, {
      title: editForm.title,
      content: editForm.content,
      category: editForm.category,
    })
    editingEntry.value = null
  } finally {
    saving.value = false
  }
}

function confirmDelete(entry: KnowledgeEntry) {
  deletingEntry.value = entry
}

async function handleDelete() {
  if (!deletingEntry.value) return
  saving.value = true
  try {
    await adminStore.deleteKnowledge(deletingEntry.value.id)
    deletingEntry.value = null
  } finally {
    saving.value = false
  }
}

function formatDate(dateStr: string): string {
  if (!dateStr) return '-'
  const d = new Date(dateStr)
  return d.toLocaleDateString('zh-CN')
}

onMounted(() => {
  fetchData()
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
  flex-wrap: wrap;
}

.search-input {
  flex: 1;
  min-width: 200px;
  padding: 8px 12px;
  border: 1px solid #ddd;
  border-radius: 6px;
  font-size: 0.9rem;
  outline: none;
}

.search-input:focus {
  border-color: #D4A574;
}

.filter-select {
  padding: 8px 12px;
  border: 1px solid #ddd;
  border-radius: 6px;
  font-size: 0.9rem;
  outline: none;
  background: #fff;
}

.btn-search {
  padding: 8px 20px;
  background: #8B4513;
  color: #fff;
  border: none;
  border-radius: 6px;
  cursor: pointer;
  font-size: 0.9rem;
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

.data-table {
  width: 100%;
  border-collapse: collapse;
  background: #fff;
  border-radius: 8px;
  overflow: hidden;
  border: 1px solid #e8dfd3;
}

.data-table th {
  background: #faf7f2;
  padding: 10px 12px;
  text-align: left;
  font-size: 0.8rem;
  font-weight: 600;
  color: #666;
  white-space: nowrap;
}

.data-table td {
  padding: 10px 12px;
  border-top: 1px solid #f0ebe3;
  font-size: 0.85rem;
  color: #2C1810;
}

.cell-title {
  max-width: 200px;
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}

.cell-date {
  font-size: 0.8rem;
  color: #888;
  white-space: nowrap;
}

.cell-actions {
  display: flex;
  gap: 4px;
}

.action-btn {
  padding: 4px 10px;
  border: 1px solid #ddd;
  border-radius: 4px;
  cursor: pointer;
  font-size: 0.8rem;
  background: #fff;
  transition: all 0.15s;
}

.action-btn--edit:hover {
  border-color: #D4A574;
  color: #8B4513;
}

.action-btn--delete:hover {
  border-color: #c0392b;
  color: #c0392b;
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
  max-width: 600px;
  max-height: 80vh;
  overflow-y: auto;
}

.modal--small {
  max-width: 400px;
}

.modal h2 {
  margin: 0 0 16px;
  font-size: 1.1rem;
  color: #2C1810;
}

.form-group {
  margin-bottom: 14px;
}

.form-group label {
  display: block;
  font-size: 0.85rem;
  font-weight: 600;
  color: #2C1810;
  margin-bottom: 4px;
}

.form-input, .form-textarea {
  width: 100%;
  padding: 8px 12px;
  border: 1px solid #ddd;
  border-radius: 6px;
  font-size: 0.9rem;
  font-family: inherit;
  outline: none;
  box-sizing: border-box;
}

.form-textarea {
  resize: vertical;
}

.modal-actions {
  display: flex;
  gap: 8px;
  justify-content: flex-end;
  margin-top: 16px;
}

.btn-cancel {
  padding: 8px 20px;
  border: 1px solid #ddd;
  border-radius: 6px;
  background: #fff;
  cursor: pointer;
  font-size: 0.9rem;
}

.btn-submit {
  padding: 8px 20px;
  background: #8B4513;
  color: #fff;
  border: none;
  border-radius: 6px;
  cursor: pointer;
  font-size: 0.9rem;
}

.btn-delete-confirm {
  padding: 8px 20px;
  background: #c0392b;
  color: #fff;
  border: none;
  border-radius: 6px;
  cursor: pointer;
  font-size: 0.9rem;
}
</style>
