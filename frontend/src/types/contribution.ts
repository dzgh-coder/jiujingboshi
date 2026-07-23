export interface Contribution {
  id: number
  title: string
  content: string
  category: string
  status: 'pending' | 'approved' | 'rejected'
  reject_reason?: string
  submitter_id: number
  submitter_name: string
  created_at: string
  updated_at: string
  review_note?: string
}

export interface ContributionCreate {
  title: string
  content: string
  category: string
  alcohol_type?: string
  references?: string
}

export interface ContributionListResponse {
  items: Contribution[]
  total: number
  page: number
  page_size: number
}
