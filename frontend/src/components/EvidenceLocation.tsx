import { formatLocation } from '../utils/evidence'

export function EvidenceLocation({ locator }: { locator: Record<string, unknown> }) {
  return <details className="evidence-location">
    <summary>{formatLocation(locator)}</summary>
    <pre>{JSON.stringify(locator, null, 2)}</pre>
  </details>
}
