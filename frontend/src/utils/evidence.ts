export function formatLocation(locator: Record<string, unknown>): string {
  const number = (key: string) => typeof locator[key] === 'number' ? locator[key] : undefined
  const page = number('page')
  const paragraph = number('paragraph')
  const line = number('line')
  const table = number('table')
  const row = number('row')
  const parent = locator.parent
  const prefix = parent && typeof parent === 'object' && !Array.isArray(parent)
    ? formatLocation(parent as Record<string, unknown>) + ' · '
    : ''
  if (page !== undefined) return [`第 ${page} 页`, paragraph === undefined ? '' : `第 ${paragraph} 段`].filter(Boolean).join(' · ')
  if (line !== undefined) return `第 ${line} 行`
  if (table !== undefined) {
    return prefix + [`表格 ${table}`, row === undefined ? '' : `第 ${row} 行`,
      typeof locator.column === 'number' ? `第 ${locator.column} 列` : '',
      typeof locator.cell_paragraph === 'number' ? `第 ${locator.cell_paragraph} 段` : '',
    ].filter(Boolean).join(' · ')
  }
  if (row !== undefined) return `第 ${row} 行` + (typeof locator.column === 'string' ? ` · ${locator.column} 列` : '')
  if (paragraph !== undefined) return `第 ${paragraph} 段`
  return '位置详情'
}

export function formatSize(bytes: number | null | undefined): string {
  if (bytes == null) return '—'
  if (bytes < 1024) return `${bytes} B`
  if (bytes < 1024 ** 2) return `${(bytes / 1024).toFixed(1)} KiB`
  return `${(bytes / 1024 ** 2).toFixed(1)} MiB`
}
