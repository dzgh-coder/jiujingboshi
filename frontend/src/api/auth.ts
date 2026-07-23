import apiClient from './client'

export async function login(username: string, password: string): Promise<{ access_token: string; role: string; username: string }> {
  const response = await apiClient.post('/auth/login', { username, password })
  return response.data
}

export async function register(username: string, password: string): Promise<{ access_token: string; role: string; username: string }> {
  const response = await apiClient.post('/auth/register', { username, password })
  return response.data
}
