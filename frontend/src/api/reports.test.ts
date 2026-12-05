import { describe, expect, it, vi } from 'vitest'

const client = vi.hoisted(() => ({ get: vi.fn(), post: vi.fn() }))
vi.mock('axios', () => ({ default: client }))

import { getReport, startReport } from './reports'

describe('report API', () => {
  it('sends writing tasks and pasted audits as separate JSON contracts', async () => {
    client.post.mockResolvedValue({ data: { id: 'task' } })
    await startReport('generation', 'Summarize', ['one'], null)
    expect(client.post).toHaveBeenLastCalledWith('/api/v1/generations', {
      instruction: 'Summarize', document_ids: ['one'],
    })
    await startReport('audit', 'Input text', [], null)
    expect(client.post).toHaveBeenLastCalledWith('/api/v1/audits', {
      text: 'Input text', document_ids: [],
    })
  })

  it('sends the audit file and each selected material in the multipart form', async () => {
    client.post.mockResolvedValue({ data: { id: 'task' } })
    const file = new File(['evidence'], 'audit.txt')
    await startReport('audit', '', ['one', 'two'], file)
    const [url, form] = client.post.mock.lastCall!
    expect(url).toBe('/api/v1/audits/import')
    expect(form.get('file')).toBe(file)
    expect(form.getAll('document_ids')).toEqual(['one', 'two'])
  })

  it('can reopen the persisted report through its URL', async () => {
    client.get.mockResolvedValueOnce({ data: { report_id: 'persisted' } })
    const { signal } = new AbortController()
    expect(await getReport('persisted', signal)).toEqual({ report_id: 'persisted' })
    expect(client.get).toHaveBeenCalledWith('/api/v1/reports/persisted', { signal })
  })
})
