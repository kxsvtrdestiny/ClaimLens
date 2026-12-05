import axios from 'axios'
import type { Evidence } from '../types/documents'
import type { VerificationStatus } from './verification'

export interface Claim {
  id: string
  report_id: string
  text: string
  source_quote: string
  claim_type: string
  entities: string[]
  quantities: { value: string; unit: string | null }[]
  conditions: string[]
  source_type: 'direct' | 'paraphrased' | 'synthesized' | 'inferred' | 'external' | 'model_generated'
  source_rationale: string
  needs_human_review: boolean
  verification_status: VerificationStatus
  candidates: Evidence[]
}

export interface Extraction {
  report_id: string
  model: string
  claims: Claim[]
}

export async function extractClaims(text: string, documentIds: string[]) {
  const response = await axios.post<Extraction>('/api/v1/claims/extract', {
    text,
    document_ids: documentIds,
  })
  return response.data
}
