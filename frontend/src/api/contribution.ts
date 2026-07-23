import apiClient from './client'
import type { Contribution, ContributionListResponse } from '../types/contribution'

export async function submitTextContribution(data: {
  title: string
  content: string
  category?: string
  alcohol_type?: string
  references?: string
}): Promise<Contribution> {
  const response = await apiClient.post('/contribute/text', data)
  return response.data
}

export async function uploadFileContribution(file: File, metadata?: { category?: string; alcohol_type?: string }): Promise<Contribution> {
  const formData = new FormData()
  formData.append('file', file)
  if (metadata?.category) formData.append('category', metadata.category)
  if (metadata?.alcohol_type) formData.append('alcohol_type', metadata.alcohol_type)
  const response = await apiClient.post('/contribute/upload', formData, {
    headers: { 'Content-Type': 'multipart/form-data' },
  })
  return response.data
}

export async function getMyContributions(params: {
  page?: number
  page_size?: number
  status?: string
}): Promise<ContributionListResponse> {
  const response = await apiClient.get<ContributionListResponse>('/contribute/my', { params })
  return response.data
}
