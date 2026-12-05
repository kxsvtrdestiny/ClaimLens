import { describe, expect, it, vi } from 'vitest'

const client = vi.hoisted(() => ({ get: vi.fn(), post: vi.fn() }))
vi.mock('axios', () => ({
  default: { create: () => client, isAxiosError: (error: unknown) => error instanceof Error },
}))

import { errorMessage, loadDocument, uploadDocument } from './documents'

describe('materials API', () => {
  it('sends the original file as multipart and returns duplicate information', async () => {
    const result = { document: { id: 'example' }, duplicate: true }
    client.post.mockResolvedValueOnce({ data: result })
    const file = new File(['source'], 'sample.txt')
    expect(await uploadDocument(file)).toEqual(result)
    const [path, data] = client.post.mock.lastCall!
    expect(path).toBe('/upload')
    expect(data.get('file')).toBe(file)
  })

  it('loads document details together with the evidence list', async () => {
    const material = { id: 'example' }
    const evidence = [{ content: 'source' }]
    client.get.mockResolvedValueOnce({ data: material }).mockResolvedValueOnce({ data: evidence })
    const { signal } = new AbortController()
    expect(await loadDocument('example', signal)).toEqual({ document: material, evidence })
    expect(client.get).toHaveBeenCalledWith('/example/evidence', { signal })
  })

  it('surfaces parser failures from the backend', () => {
    const error = Object.assign(new Error(), { response: { data: { detail: 'File is empty' } } })
    expect(errorMessage(error)).toBe('File is empty')
  })
})
