import axios from 'axios'

interface RecentReport {
  id: string
  kind: 'audit' | 'generation'
  title: string
  created_at: string
  claim_count: number
  pending_count: number
  contradicted_count: number
}

export interface WorkbenchSummary {
  material_count: number
  audit_count: number
  claim_count: number
  pending_count: number
  contradicted_count: number
  recent_reports: RecentReport[]
}

export async function loadDashboard(signal: AbortSignal) {
  return (await axios.get<WorkbenchSummary>('/api/v1/dashboard', { signal })).data
}
