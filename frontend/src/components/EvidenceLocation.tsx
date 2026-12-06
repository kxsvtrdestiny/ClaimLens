import { formatLocation } from '../utils/evidence'

export function EvidenceLocation({ locator }: { locator: Record<string, unknown> }) {
  return <details className="evidence-location">
    <summary>{formatLocation(locator)}{locator.ocr === true && ' · 图片文字 OCR'}</summary>
    <pre>{JSON.stringify(locator, null, 2)}</pre>
  </details>
}
