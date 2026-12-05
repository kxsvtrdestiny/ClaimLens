import axios from 'axios'
import type { Claim } from './claims'
import type { Evidence } from '../types/documents'

export interface Version {
  id: string
  version_number: number
  content_hash: string
  change_summary: string | null
  created_at: string
}

export interface Impact {
  version_number: number
  claim: Omit<Claim, 'candidates'>
  evidence_ids: string[]
  upstream_ids: string[]
}

export interface Changes {
  version: Version
  identical: boolean
  changes: { kind: 'added' | 'modified' | 'deleted'; before: Evidence | null; after: Evidence | null }[]
  affected: Impact[]
}

export interface GraphNode {
  id: string
  kind: 'claim' | 'evidence'
  label: string
  claim: Omit<Claim, 'candidates'> | null
  evidence: Evidence | null
  filename: string | null
  report_available: boolean
}

export interface Graph {
  nodes: GraphNode[]
  edges: { id: string; source: string; target: string; relation: string; rationale: string | null }[]
}

function documentUrl(id: string) {
  return '/api/v1/documents/' + encodeURIComponent(id)
}

export async function loadVersions(id: string, signal: AbortSignal) {
  return (await axios.get<Version[]>(documentUrl(id) + '/versions', { signal })).data
}

export async function loadChanges(id: string, version: number, signal: AbortSignal) {
  return (await axios.get<Changes>(documentUrl(id) + '/versions/' + version, { signal })).data
}

export async function updateVersion(id: string, file: File, preview: boolean, summary: string) {
  const body = new FormData()
  body.append('file', file)
  if (!preview && summary.trim()) body.append('change_summary', summary.trim())
  const path = preview ? '/check-changes' : '/versions'
  return (await axios.post<Changes>(documentUrl(id) + path, body)).data
}

export async function loadLineage(id: string, signal: AbortSignal) {
  return (await axios.get<Graph>('/api/v1/claims/' + encodeURIComponent(id) + '/lineage', { signal })).data
}

export async function addDependency(id: string, upstreamId: string, rationale: string) {
  const url = '/api/v1/claims/' + encodeURIComponent(id) + '/dependencies'
  await axios.post(url, { upstream_id: upstreamId, rationale })
}
