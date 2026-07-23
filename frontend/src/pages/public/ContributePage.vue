<template>
  <div class="contribute-page">
    <NavBar />
    <div class="page-content">
      <h1 class="page-title">贡献知识</h1>
      <p class="page-desc">分享你的酒类知识，帮助更多人了解酒文化的魅力</p>

      <div class="tab-switch">
        <button
          :class="{ 'tab-btn--active': activeTab === 'text' }"
          class="tab-btn"
          @click="activeTab = 'text'"
        >
          文字贡献
        </button>
        <button
          :class="{ 'tab-btn--active': activeTab === 'upload' }"
          class="tab-btn"
          @click="activeTab = 'upload'"
        >
          上传文档
        </button>
      </div>

      <!-- Text Contribution -->
      <div v-if="activeTab === 'text'" class="tab-content">
        <div class="form-group">
          <label>分类选择</label>
          <select v-model="textForm.category" class="form-select">
            <option value="">请选择分类</option>
            <option v-for="cat in flatCategories" :key="cat.id" :value="cat.name">
              {{ '--'.repeat(cat.depth || 0) }}{{ cat.name }}
            </option>
          </select>
        </div>
        <div class="form-group">
          <label>酒类分类</label>
          <select v-model="textForm.alcoholType" class="form-select">
            <option value="">请选择酒类</option>
            <option value="白酒">白酒</option>
            <option value="黄酒">黄酒</option>
            <option value="葡萄酒">葡萄酒</option>
            <option value="啤酒">啤酒</option>
            <option value="烈性酒">烈性酒</option>
            <option value="其他">其他</option>
          </select>
        </div>
        <div class="form-group">
          <label>标题</label>
          <input v-model="textForm.title" type="text" class="form-input" placeholder="请输入知识标题" />
        </div>
        <div class="form-group">
          <label>内容</label>
          <textarea
            v-model="textForm.content"
            class="form-textarea"
            rows="10"
            placeholder="请输入知识内容（支持 Markdown 格式）"
          ></textarea>
        </div>
        <div class="form-group">
          <label>参考资料</label>
          <input v-model="textForm.references" type="text" class="form-input" placeholder="参考资料链接（选填）" />
        </div>
        <button class="btn-submit" :disabled="submitting" @click="submitText">
          {{ submitting ? '提交中...' : '提交贡献' }}
        </button>
      </div>

      <!-- Upload Contribution -->
      <div v-if="activeTab === 'upload'" class="tab-content">
        <div class="form-group">
          <label>分类选择</label>
          <select v-model="uploadForm.category" class="form-select">
            <option value="">请选择分类</option>
            <option v-for="cat in flatCategories" :key="cat.id" :value="cat.name">
              {{ '--'.repeat(cat.depth || 0) }}{{ cat.name }}
            </option>
          </select>
        </div>
        <div class="form-group">
          <label>酒类分类</label>
          <select v-model="uploadForm.alcoholType" class="form-select">
            <option value="">请选择酒类</option>
            <option value="白酒">白酒</option>
            <option value="黄酒">黄酒</option>
            <option value="葡萄酒">葡萄酒</option>
            <option value="啤酒">啤酒</option>
            <option value="烈性酒">烈性酒</option>
            <option value="其他">其他</option>
          </select>
        </div>
        <div class="upload-zone" :class="{ 'upload-zone--dragover': isDragover }"
          @dragover.prevent="isDragover = true"
          @dragleave.prevent="isDragover = false"
          @drop.prevent="handleDrop"
        >
          <div v-if="!uploadFile" class="upload-prompt" @click="triggerUpload">
            <span class="upload-icon">📄</span>
            <span>拖拽文件到此处，或点击选择</span>
            <span class="upload-hint">支持 PDF / TXT / Markdown / 图片格式</span>
          </div>
          <div v-else class="upload-file-info">
            <span class="file-icon">{{ getFileIcon(uploadFile.name) }}</span>
            <span class="file-name">{{ uploadFile.name }}</span>
            <span class="file-size">{{ formatFileSize(uploadFile.size) }}</span>
            <button class="file-remove" @click="uploadFile = null">✕</button>
          </div>
          <input ref="fileInputRef" type="file" class="file-input-hidden"
            accept=".pdf,.txt,.md,.markdown,image/*"
            @change="handleFileInput" />
        </div>
        <button class="btn-submit" :disabled="!uploadFile || submitting" @click="submitUpload">
          {{ submitting ? '上传中...' : '上传文档' }}
        </button>
      </div>

      <!-- Success Toast -->
      <div v-if="successMsg" class="toast-success">
        {{ successMsg }}
      </div>

      <!-- Error Toast -->
      <div v-if="errorMsg" class="toast-error">
        {{ errorMsg }}
      </div>
    </div>
  </div>
</template>

<script setup lang="ts">
import { ref, reactive, onMounted } from 'vue'
import { getKnowledgeTree } from '../../api/knowledge'
import { submitTextContribution, uploadFileContribution } from '../../api/contribution'
import type { KnowledgeCategory } from '../../types/knowledge'
import NavBar from '../../components/common/NavBar.vue'

const activeTab = ref<'text' | 'upload'>('text')
const categories = ref<KnowledgeCategory[]>([])
const submitting = ref(false)
const successMsg = ref('')
const errorMsg = ref('')

// --- Text form ---
const textForm = reactive({
  category: '',
  alcoholType: '',
  title: '',
  content: '',
  references: '',
})

// --- Upload form ---
const uploadForm = reactive({
  category: '',
  alcoholType: '',
})
const uploadFile = ref<File | null>(null)
const fileInputRef = ref<HTMLInputElement | null>(null)
const isDragover = ref(false)

// Flatten category tree for dropdown
interface FlatCategory { id: number; name: string; depth: number }
const flatCategories = ref<FlatCategory[]>([])

function flattenTree(tree: KnowledgeCategory[], depth: number = 0): FlatCategory[] {
  const result: FlatCategory[] = []
  for (const cat of tree) {
    result.push({ id: cat.id, name: cat.name, depth })
    if (cat.children && cat.children.length > 0) {
      result.push(...flattenTree(cat.children, depth + 1))
    }
  }
  return result
}

onMounted(async () => {
  try {
    categories.value = await getKnowledgeTree()
    flatCategories.value = flattenTree(categories.value)
  } catch {
    // Categories may not be available yet; that's OK
  }
})

async function submitText() {
  if (!textForm.title || !textForm.content) {
    errorMsg.value = '请填写标题和内容'
    clearErrorAfterDelay()
    return
  }

  submitting.value = true
  try {
    await submitTextContribution({
      title: textForm.title,
      content: textForm.content,
      category: textForm.category || undefined,
      alcohol_type: textForm.alcoholType || undefined,
      references: textForm.references || undefined,
    })
    successMsg.value = '感谢贡献！内容已提交审核'
    clearSuccessAfterDelay()
    // Reset form
    textForm.title = ''
    textForm.content = ''
    textForm.category = ''
    textForm.alcoholType = ''
    textForm.references = ''
  } catch (err) {
    errorMsg.value = err instanceof Error ? err.message : '提交失败'
    clearErrorAfterDelay()
  } finally {
    submitting.value = false
  }
}

async function submitUpload() {
  if (!uploadFile.value) return

  submitting.value = true
  try {
    await uploadFileContribution(uploadFile.value, {
      category: uploadForm.category || undefined,
      alcohol_type: uploadForm.alcoholType || undefined,
    })
    successMsg.value = '感谢贡献！内容已提交审核'
    clearSuccessAfterDelay()
    uploadFile.value = null
    uploadForm.category = ''
    uploadForm.alcoholType = ''
  } catch (err) {
    errorMsg.value = err instanceof Error ? err.message : '上传失败'
    clearErrorAfterDelay()
  } finally {
    submitting.value = false
  }
}

function triggerUpload() {
  fileInputRef.value?.click()
}

function handleFileInput(e: Event) {
  const input = e.target as HTMLInputElement
  if (input.files && input.files[0]) {
    uploadFile.value = input.files[0]
  }
}

function handleDrop(e: DragEvent) {
  isDragover.value = false
  if (e.dataTransfer?.files && e.dataTransfer.files[0]) {
    uploadFile.value = e.dataTransfer.files[0]
  }
}

function getFileIcon(name: string): string {
  if (/\.pdf$/i.test(name)) return '📕'
  if (/\.(md|markdown|txt)$/i.test(name)) return '📝'
  if (/\.(png|jpg|jpeg|gif|webp|svg)$/i.test(name)) return '🖼'
  return '📎'
}

function formatFileSize(bytes: number): string {
  if (bytes < 1024) return bytes + ' B'
  if (bytes < 1024 * 1024) return (bytes / 1024).toFixed(1) + ' KB'
  return (bytes / (1024 * 1024)).toFixed(1) + ' MB'
}

let toastTimer: ReturnType<typeof setTimeout> | null = null

function clearSuccessAfterDelay() {
  if (toastTimer) clearTimeout(toastTimer)
  toastTimer = setTimeout(() => { successMsg.value = '' }, 4000)
}

function clearErrorAfterDelay() {
  if (toastTimer) clearTimeout(toastTimer)
  toastTimer = setTimeout(() => { errorMsg.value = '' }, 4000)
}
</script>

<style scoped>
.contribute-page {
  min-height: 100vh;
  background: #fafaf5;
}

.page-content {
  max-width: 800px;
  margin: 0 auto;
  padding: 32px 20px;
  position: relative;
}

.page-title {
  font-size: 1.5rem;
  color: #2C1810;
  margin: 0 0 4px;
}

.page-desc {
  color: #888;
  margin: 0 0 24px;
}

.tab-switch {
  display: flex;
  gap: 0;
  margin-bottom: 24px;
  background: #eee;
  border-radius: 8px;
  padding: 4px;
  width: fit-content;
}

.tab-btn {
  padding: 8px 24px;
  border: none;
  background: transparent;
  color: #888;
  border-radius: 6px;
  cursor: pointer;
  font-size: 0.9rem;
  transition: all 0.2s;
}

.tab-btn--active {
  background: #fff;
  color: #8B4513;
  font-weight: 600;
  box-shadow: 0 1px 3px rgba(0, 0, 0, 0.1);
}

.tab-content {
  background: #fff;
  border: 1px solid #e8dfd3;
  border-radius: 12px;
  padding: 24px;
}

.form-group {
  margin-bottom: 16px;
}

.form-group label {
  display: block;
  font-size: 0.85rem;
  font-weight: 600;
  color: #2C1810;
  margin-bottom: 6px;
}

.form-input, .form-select, .form-textarea {
  width: 100%;
  padding: 10px 14px;
  border: 1px solid #ddd;
  border-radius: 8px;
  font-size: 0.95rem;
  font-family: inherit;
  outline: none;
  transition: border-color 0.2s;
  box-sizing: border-box;
}

.form-input:focus, .form-select:focus, .form-textarea:focus {
  border-color: #D4A574;
  box-shadow: 0 0 0 3px rgba(212, 165, 116, 0.12);
}

.form-textarea {
  resize: vertical;
  min-height: 150px;
}

.btn-submit {
  padding: 12px 32px;
  background: linear-gradient(135deg, #722F37, #8B4513);
  color: #fff;
  border: none;
  border-radius: 8px;
  font-size: 1rem;
  font-weight: 600;
  cursor: pointer;
  transition: opacity 0.2s;
}

.btn-submit:hover:not(:disabled) {
  opacity: 0.92;
}

.btn-submit:disabled {
  opacity: 0.5;
  cursor: not-allowed;
}

/* Upload zone */
.upload-zone {
  border: 2px dashed #d4c5b2;
  border-radius: 12px;
  padding: 40px;
  text-align: center;
  background: #fafaf5;
  transition: all 0.2s;
  cursor: pointer;
  margin-bottom: 16px;
}

.upload-zone--dragover {
  border-color: #D4A574;
  background: rgba(212, 165, 116, 0.08);
}

.upload-prompt {
  display: flex;
  flex-direction: column;
  align-items: center;
  gap: 8px;
  color: #888;
}

.upload-icon {
  font-size: 2.5rem;
}

.upload-hint {
  font-size: 0.8rem;
  color: #bbb;
}

.upload-file-info {
  display: flex;
  align-items: center;
  gap: 8px;
  font-size: 0.9rem;
}

.file-name {
  font-weight: 600;
  color: #2C1810;
}

.file-size {
  color: #888;
  font-size: 0.8rem;
}

.file-remove {
  background: #c0392b;
  color: #fff;
  border: none;
  width: 20px;
  height: 20px;
  border-radius: 50%;
  cursor: pointer;
  font-size: 0.7rem;
  display: flex;
  align-items: center;
  justify-content: center;
}

.file-input-hidden {
  display: none;
}

/* Toast */
.toast-success, .toast-error {
  position: fixed;
  bottom: 24px;
  left: 50%;
  transform: translateX(-50%);
  padding: 12px 24px;
  border-radius: 8px;
  font-size: 0.9rem;
  box-shadow: 0 4px 20px rgba(0, 0, 0, 0.15);
  z-index: 1000;
  animation: slideUp 0.3s ease;
}

.toast-success {
  background: #d4edda;
  color: #155724;
  border: 1px solid #c3e6cb;
}

.toast-error {
  background: #f8d7da;
  color: #721c24;
  border: 1px solid #f5c6cb;
}

@keyframes slideUp {
  from { opacity: 0; transform: translateX(-50%) translateY(20px); }
  to { opacity: 1; transform: translateX(-50%) translateY(0); }
}
</style>
