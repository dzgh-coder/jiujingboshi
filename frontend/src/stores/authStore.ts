import { defineStore } from 'pinia'
import { ref, computed } from 'vue'
import { login as apiLogin, register as apiRegister } from '../api/auth'

export const useAuthStore = defineStore('auth', () => {
  const user = ref<{ id: number; username: string; role: string } | null>(null)
  const token = ref<string | null>(localStorage.getItem('access_token'))
  const username = ref<string | null>(localStorage.getItem('username'))
  const role = ref<string | null>(localStorage.getItem('user_role'))

  // Restore user from localStorage
  if (token.value && username.value) {
    user.value = { id: 0, username: username.value, role: role.value || 'user' }
  }

  const isAuthenticated = computed(() => !!token.value)
  const isAdmin = computed(() => role.value === 'admin')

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
    username.value = userData?.username || null
    role.value = userData?.role || null
    if (userData) {
      localStorage.setItem('username', userData.username)
      localStorage.setItem('user_role', userData.role)
    } else {
      localStorage.removeItem('username')
      localStorage.removeItem('user_role')
    }
  }

  async function login(username_: string, password: string) {
    const data = await apiLogin(username_, password)
    setToken(data.access_token)
    setUser({ id: 0, username: data.username || username_, role: data.role })
    return data
  }

  async function registerUser(username_: string, password: string) {
    const data = await apiRegister(username_, password)
    setToken(data.access_token)
    setUser({ id: 0, username: data.username || username_, role: data.role || 'user' })
    return data
  }

  function logout() {
    setToken(null)
    setUser(null)
  }

  return { user, token, username, role, isAuthenticated, isAdmin, setToken, setUser, login, registerUser, logout }
})
