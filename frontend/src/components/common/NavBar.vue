<template>
  <nav class="navbar">
    <div class="navbar-brand">
      <router-link to="/chat" class="brand-link">
        <span class="brand-icon">🍷</span>
        <span class="brand-text">酒经博士</span>
      </router-link>
    </div>
    <div class="navbar-links">
      <router-link to="/chat" class="nav-link" active-class="nav-link--active">问答</router-link>
      <router-link to="/contribute" class="nav-link" active-class="nav-link--active">贡献知识</router-link>
      <router-link to="/contribute/my" class="nav-link" active-class="nav-link--active">我的贡献</router-link>
      <router-link v-if="authStore.isAdmin" to="/admin/knowledge" class="nav-link nav-link--admin" active-class="nav-link--active">管理端</router-link>
    </div>
    <div class="navbar-user">
      <div v-if="authStore.isAuthenticated" class="user-menu">
        <button class="user-menu-trigger" @click="toggleMenu">
          <span class="user-avatar">👤</span>
          <span class="user-name">{{ authStore.username }}</span>
          <span class="menu-arrow">▼</span>
        </button>
        <div v-if="menuOpen" class="user-dropdown" @click.stop>
          <div class="dropdown-item user-info">
            <span class="label">用户名</span>
            <span>{{ authStore.username }}</span>
          </div>
          <div class="dropdown-item user-info">
            <span class="label">角色</span>
            <span>{{ authStore.isAdmin ? '管理员' : '普通用户' }}</span>
          </div>
          <button class="dropdown-item logout-btn" @click="handleLogout">退出登录</button>
        </div>
      </div>
      <router-link v-else to="/login" class="nav-link">登录</router-link>
    </div>
  </nav>
</template>

<script setup lang="ts">
import { ref, onMounted, onUnmounted } from 'vue'
import { useRouter } from 'vue-router'
import { useAuthStore } from '../../stores/authStore'

const authStore = useAuthStore()
const router = useRouter()
const menuOpen = ref(false)

function toggleMenu() {
  menuOpen.value = !menuOpen.value
}

function handleLogout() {
  authStore.logout()
  menuOpen.value = false
  router.push('/login')
}

function closeMenu(_e: MouseEvent) {
  if (menuOpen.value) {
    menuOpen.value = false
  }
}

onMounted(() => {
  document.addEventListener('click', closeMenu)
})

onUnmounted(() => {
  document.removeEventListener('click', closeMenu)
})
</script>

<style scoped>
.navbar {
  display: flex;
  align-items: center;
  justify-content: space-between;
  padding: 0 24px;
  height: 56px;
  background: linear-gradient(135deg, #722F37, #8B4513);
  color: #fff;
  box-shadow: 0 2px 8px rgba(0, 0, 0, 0.15);
  position: sticky;
  top: 0;
  z-index: 100;
}

.brand-link {
  display: flex;
  align-items: center;
  gap: 8px;
  text-decoration: none;
  color: #fff;
  font-weight: 700;
  font-size: 1.2rem;
}

.brand-icon {
  font-size: 1.5rem;
}

.navbar-links {
  display: flex;
  gap: 4px;
  align-items: center;
}

.nav-link {
  color: rgba(255, 255, 255, 0.85);
  text-decoration: none;
  padding: 8px 16px;
  border-radius: 6px;
  font-size: 0.95rem;
  transition: all 0.2s ease;
}

.nav-link:hover {
  background: rgba(255, 255, 255, 0.15);
  color: #fff;
}

.nav-link--active {
  background: rgba(255, 255, 255, 0.2);
  color: #fff;
  font-weight: 600;
}

.nav-link--admin {
  border: 1px solid rgba(255, 255, 255, 0.4);
}

.navbar-user {
  position: relative;
}

.user-menu-trigger {
  display: flex;
  align-items: center;
  gap: 6px;
  background: rgba(255, 255, 255, 0.15);
  border: none;
  color: #fff;
  padding: 6px 12px;
  border-radius: 6px;
  cursor: pointer;
  font-size: 0.9rem;
  transition: background 0.2s;
}

.user-menu-trigger:hover {
  background: rgba(255, 255, 255, 0.25);
}

.menu-arrow {
  font-size: 0.6rem;
  margin-left: 2px;
}

.user-dropdown {
  position: absolute;
  top: calc(100% + 8px);
  right: 0;
  background: #fff;
  color: #2C1810;
  border-radius: 8px;
  box-shadow: 0 4px 20px rgba(0, 0, 0, 0.15);
  min-width: 180px;
  overflow: hidden;
  z-index: 200;
}

.dropdown-item {
  padding: 10px 16px;
  font-size: 0.9rem;
}

.dropdown-item.user-info {
  display: flex;
  justify-content: space-between;
  align-items: center;
  gap: 12px;
  border-bottom: 1px solid #eee;
}

.dropdown-item.user-info .label {
  color: #888;
  font-size: 0.8rem;
}

.logout-btn {
  width: 100%;
  text-align: left;
  border: none;
  background: none;
  cursor: pointer;
  color: #c0392b;
  font-size: 0.9rem;
}

.logout-btn:hover {
  background: #fdf2f2;
}
</style>
