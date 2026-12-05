import { describe, expect, it } from 'vitest'
import { formatLocation, formatSize } from './evidence'

describe('evidence location labels', () => {
  it('recognizes text, PDF, and CSV locations', () => {
    expect(formatLocation({ line: 1, char_start: 0, char_end: 13 })).toBe('第 1 行')
    expect(formatLocation({ page: 3, paragraph: 2 })).toBe('第 3 页 · 第 2 段')
    expect(formatLocation({ row: 5, column: 'value' })).toBe('第 5 行 · value 列')
  })

  it('includes the parent location of a nested Word table', () => {
    expect(formatLocation({
      parent: { table: 1, row: 2, column: 1 }, table: 2, row: 3, column: 4, cell_paragraph: 1,
    })).toBe('表格 1 · 第 2 行 · 第 1 列 · 表格 2 · 第 3 行 · 第 4 列 · 第 1 段')
  })

  it('formats missing and present file sizes', () => {
    expect(formatSize(null)).toBe('—')
    expect(formatSize(42)).toBe('42 B')
    expect(formatSize(10240)).toBe('10.0 KiB')
  })
})
