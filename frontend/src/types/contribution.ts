export interface Contribution {
  id: number
  title: string
  content: string
  category: string
  status: 'pending' | 'approved' | 'rejected'
  submitterId: number
  submitterName: string
  createdAt: string
  updatedAt: string
  reviewNote?: string
}

export interface ContributionCreate {
  title: string
  content: string
  category: string
}
