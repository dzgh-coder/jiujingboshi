<template>
  <div class="image-uploader">
    <div
      v-if="!preview"
      class="upload-zone"
      :class="{ 'upload-zone--dragover': isDragover }"
      @click="triggerFileInput"
      @dragover.prevent="isDragover = true"
      @dragleave.prevent="isDragover = false"
      @drop.prevent="handleDrop"
      @paste="handlePaste"
    >
      <span class="upload-icon">📷</span>
      <span class="upload-text">点击或拖拽上传图片</span>
      <span class="upload-hint">支持粘贴截图</span>
    </div>
    <div v-else class="preview-container">
      <img :src="preview" alt="预览" class="preview-image" />
      <button class="remove-btn" @click="clearPreview">✕</button>
    </div>
    <input
      ref="fileInput"
      type="file"
      accept="image/*"
      class="file-input-hidden"
      @change="handleFileInput"
    />
  </div>
</template>

<script setup lang="ts">
import { ref, onUnmounted } from 'vue'

const emit = defineEmits<{
  file: [file: File]
  clear: []
}>()

const preview = ref<string | null>(null)
const fileInput = ref<HTMLInputElement | null>(null)
const isDragover = ref(false)

function triggerFileInput() {
  fileInput.value?.click()
}

function handleFileInput(e: Event) {
  const input = e.target as HTMLInputElement
  if (input.files && input.files[0]) {
    setFile(input.files[0])
  }
}

function handleDrop(e: DragEvent) {
  isDragover.value = false
  if (e.dataTransfer?.files && e.dataTransfer.files[0]) {
    setFile(e.dataTransfer.files[0])
  }
}

function handlePaste(e: ClipboardEvent) {
  const items = e.clipboardData?.items
  if (items) {
    for (const item of items) {
      if (item.type.startsWith('image/')) {
        const file = item.getAsFile()
        if (file) setFile(file)
        break
      }
    }
  }
}

function setFile(file: File) {
  preview.value = URL.createObjectURL(file)
  emit('file', file)
}

function clearPreview() {
  if (preview.value) {
    URL.revokeObjectURL(preview.value)
  }
  preview.value = null
  emit('clear')
}

onUnmounted(() => {
  if (preview.value) {
    URL.revokeObjectURL(preview.value)
  }
})
</script>

<style scoped>
.image-uploader {
  position: relative;
}

.upload-zone {
  display: flex;
  flex-direction: column;
  align-items: center;
  gap: 4px;
  padding: 16px;
  border: 2px dashed #d4c5b2;
  border-radius: 8px;
  cursor: pointer;
  transition: all 0.2s;
  background: #fafaf5;
}

.upload-zone:hover,
.upload-zone--dragover {
  border-color: #D4A574;
  background: rgba(212, 165, 116, 0.08);
}

.upload-icon {
  font-size: 1.5rem;
}

.upload-text {
  font-size: 0.85rem;
  color: #2C1810;
}

.upload-hint {
  font-size: 0.75rem;
  color: #999;
}

.preview-container {
  position: relative;
  display: inline-block;
}

.preview-image {
  max-width: 200px;
  max-height: 200px;
  border-radius: 8px;
  border: 1px solid #ddd;
  object-fit: cover;
}

.remove-btn {
  position: absolute;
  top: -6px;
  right: -6px;
  width: 22px;
  height: 22px;
  border-radius: 50%;
  background: #c0392b;
  color: #fff;
  border: none;
  cursor: pointer;
  font-size: 0.75rem;
  display: flex;
  align-items: center;
  justify-content: center;
}

.file-input-hidden {
  display: none;
}
</style>
