import axios from 'axios'
import type { Claim } from './claims'
import type { Evidence } from '../types/documents'

export type ReportKind = 'generation' | 'audit'

export interface Report {
  report_id: string
  kind: ReportKind
  text: string
  model: string
  instruction: string | null
  input_filename: string | null
  generation_prompt_version: string | null
  material_versions: {
    document_id: string
    filename: string
    document_version: number
    version_id: string
    content_hash: string
  }[]
  generation_evidence: {
    evidence_id: string
    document_id: string
    locator: Record<string, unknown>
    excerpt: string
  }[]
  claims: (Omit<Claim, 'candidates'> & {
    relations: { id: string; relation_type: string; evidence: Evidence }[]
  })[]
}

interface Run {
  id: string
  report: Report
}

export async function startReport(
  kind: ReportKind, text: string, documentIds: string[], file: File | null,
) {
  const document_ids = documentIds
  if (kind === 'generation') {
    return (await axios.post<Run>('/api/v1/generations', { instruction: text, document_ids })).data
  }
  if (file) {
    const body = new FormData()
    body.append('file', file)
    documentIds.forEach(id => body.append('document_ids', id))
    return (await axios.post<Run>('/api/v1/audits/import', body)).data
  }
  return (await axios.post<Run>('/api/v1/audits', { text, document_ids })).data
}

export async function getReport(id: string, signal: AbortSignal) {
  return (await axios.get<Report>('/api/v1/reports/' + encodeURIComponent(id), { signal })).data
}
