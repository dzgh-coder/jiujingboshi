import { defineStore } from 'pinia'
import { ref, computed } from 'vue'

export const useAuthStore = defineStore('auth', () => {
  const user = ref<{ id: number; username: string; role: string } | null>(null)
  const token = ref<string | null>(localStorage.getItem('access_token'))

  const isAuthenticated = computed(() => !!token.value)
  const isAdmin = computed(() => user.value?.role === 'admin')

  function setToken(newToken: string | null) {
    token.value = newToken
    if (newToken) {
      localStorage.setItem('access_token', newToken)
    } else {
      localStorage.removeItem('access_token')
    }
  }

  function setUser(userData: { id: number; username: string; role: string } | null) {
    user.value = userData
    if (userData) {
      localStorage.setItem('user_role', userData.role)
    } else {
      localStorage.removeItem('user_role')
    }
  }

  function logout() {
    setToken(null)
    setUser(null)
  }

  return { user, token, isAuthenticated, isAdmin, setToken, setUser, logout }
})
