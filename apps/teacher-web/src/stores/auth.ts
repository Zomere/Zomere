import { defineStore } from 'pinia'
import { computed, ref } from 'vue'
import { api } from '@/api/client'
import type { User } from '@/types'
export const useAuthStore = defineStore('auth', () => {
  const user = ref<User | null>(null)
  const initialized = ref(false)
  const isAdmin = computed(() => user.value?.role === 'admin')
  const home = computed(() => user.value?.role === 'tech' ? '/system' : '/dashboard')
  async function restore() {
    if (initialized.value) return
    if (sessionStorage.getItem('qg-token')) {
      try { user.value = await api.get<User>('/me') } catch { user.value = null }
    }
    initialized.value = true
  }
  async function login(username: string, password: string) {
    const data = await api.post<{user:User;token:string}>('/teacher-auth/login', {username,password})
    user.value = data.user; sessionStorage.setItem('qg-token', data.token); initialized.value = true
  }
  function logout() { user.value = null; sessionStorage.removeItem('qg-token'); initialized.value = true }
  return { user, initialized, isAdmin, home, restore, login, logout }
})
