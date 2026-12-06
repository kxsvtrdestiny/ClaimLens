import axios from 'axios'
import type { Evidence } from '../types/documents'

export const verificationLabels = {
  pending: '待核验',
  supported: '支持',
  partially_supported: '部分支持',
  contradicted: '矛盾',
  unsupported: '证据不足',
  unverifiable: '无法验证',
  needs_reaudit: '待重新核验',
} as const

export type VerificationStatus = keyof typeof verificationLabels

export interface VerificationResult {
  id: string
  verification_status: VerificationStatus
  reason: string
  citations: { evidence_id: string; quote: string; evidence: Evidence }[]
  rule_results: {
    kind: 'number' | 'unit' | 'condition'
    result: 'match' | 'mismatch'
    expected: string
    observed: string
    evidence_id: string
  }[]
  reviewed_at: string
}

function url(claimId: string) {
  return `/api/v1/claims/${encodeURIComponent(claimId)}/verification`
}

export async function loadVerification(claimId: string, signal: AbortSignal) {
  return (await axios.get<VerificationResult[]>(url(claimId), { signal })).data
}

export async function verify(claimId: string, signal: AbortSignal) {
  return (await axios.post<VerificationResult>(url(claimId), undefined, { signal })).data
}

export interface ReportProgress {
  id: string
  status: VerificationStatus
  task: 'queued' | 'running' | 'failed' | 'complete' | null
  error: string | null
}

function progressUrl(reportId: string) {
  return '/api/v1/reports/' + encodeURIComponent(reportId) + '/verification-progress'
}

export async function reportProgress(reportId: string, signal: AbortSignal) {
  return (await axios.get<ReportProgress[]>(progressUrl(reportId), { signal })).data
}

export async function retryReport(reportId: string) {
  return (await axios.post<ReportProgress[]>(progressUrl(reportId))).data
}
