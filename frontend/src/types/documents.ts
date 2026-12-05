export interface Material {
  id: string
  filename: string
  file_type: 'pdf' | 'docx' | 'csv' | 'txt'
  content_hash: string
  current_version: number
  size_bytes?: number | null
  parse_status?: 'parsed'
  created_at: string
  updated_at: string
}

export interface Evidence {
  evidence_id: string
  document_id: string
  document_version: number
  evidence_type: 'text' | 'table_cell'
  content: string
  locator: Record<string, unknown>
  content_hash: string
}
