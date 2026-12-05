import axios from 'axios'
import type { Evidence, Material } from '../types/documents'

const api = axios.create({ baseURL: '/api/v1/documents' })

export async function listDocuments(signal: AbortSignal) {
  return (await api.get<Material[]>('', { signal })).data
}

export async function loadDocument(id: string, signal: AbortSignal) {
  const path = '/' + encodeURIComponent(id)
  const [document, evidence] = await Promise.all([
    api.get<Material>(path, { signal }),
    api.get<Evidence[]>(path + '/evidence', { signal }),
  ])
  return { document: document.data, evidence: evidence.data }
}

export async function uploadDocument(file: File) {
  const data = new FormData()
  data.append('file', file)
  return (await api.post<{ document: Material; duplicate: boolean }>('/upload', data)).data
}

export function errorMessage(error: unknown) {
  if (axios.isAxiosError(error) && typeof error.response?.data?.detail === 'string') {
    return error.response.data.detail
  }
  return '请求失败，请确认 ClaimLens 后端已启动。'
}
