import { useEffect, useRef, useState } from 'react'
import { Link } from 'react-router-dom'
import { errorMessage } from '../api/documents'
import { loadVerification, verificationLabels, verify } from '../api/verification'
import type { VerificationResult, VerificationStatus } from '../api/verification'

const ruleLabels = { number: '数值', unit: '单位', condition: '时间或次数' } as const
const dateFormat = new Intl.DateTimeFormat('zh-CN', { dateStyle: 'medium', timeStyle: 'short' })

export function ClaimVerification({ claimId, status, filenames, onVerified }: {
  claimId: string
  status: VerificationStatus
  filenames: Map<string, string>
  onVerified?: () => void
}) {
  const [history, setHistory] = useState<VerificationResult[]>([])
  const [fresh, setFresh] = useState(false)
  const [selected, setSelected] = useState(0)
  const [loading, setLoading] = useState(true)
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState('')
  const currentRequest = useRef<AbortController | null>(null)

  useEffect(() => {
    const controller = new AbortController()
    loadVerification(claimId, controller.signal).then(setHistory).catch(reason => {
      if (!controller.signal.aborted) setError(errorMessage(reason))
    }).finally(() => {
      if (!controller.signal.aborted) setLoading(false)
    })
    return () => {
      controller.abort()
      currentRequest.current?.abort()
    }
  }, [claimId])

  async function runVerification() {
    const controller = new AbortController()
    currentRequest.current = controller
    setBusy(true)
    setError('')
    try {
      const result = await verify(claimId, controller.signal)
      setHistory(items => [result, ...items])
      setSelected(0)
      setFresh(true)
      onVerified?.()
    } catch (reason) {
      if (!controller.signal.aborted) setError(errorMessage(reason))
    } finally {
      if (!controller.signal.aborted) setBusy(false)
    }
  }

  const stale = status === 'needs_reaudit' && !fresh
  const latest = stale ? status : history[0]?.verification_status ?? status
  const result = history[selected]
  return <section className="verification-panel" aria-label="证据核验">
    <div className="section-bar">
      <span className="status-pill" data-status={latest}>{verificationLabels[latest]}</span>
      <button type="button" disabled={busy || loading} onClick={() => void runVerification()}>
        {busy ? '正在核验…' : history.length ? '重新核验' : '核验此主张'}
      </button>
    </div>
    {busy && <p role="status">正在比对材料与主张。</p>}
    {error && <p className="error" role="alert">{error}</p>}
    {stale && <p>材料或上游主张有变更，下方记录来自之前的核验。</p>}
    {result && <>
      {history.length > 1 && <label className="history-picker">
        核验历史
        <select value={selected} onChange={event => setSelected(Number(event.target.value))}>
          {history.map((item, index) => <option key={item.id} value={index}>
            {dateFormat.format(new Date(item.reviewed_at))} · {verificationLabels[item.verification_status]}
          </option>)}
        </select>
      </label>}
      <p className="verification-reason">{result.reason}</p>
      {result.citations.map(({ evidence, quote }, index) => <article className="report-evidence" key={`${evidence.evidence_id}-${index}`}>
        <Link to={`/documents/${evidence.document_id}`}>{filenames.get(evidence.document_id) ?? '查看原始材料'}</Link>
        {' · 版本 '}{evidence.document_version}
        <blockquote>{quote}</blockquote>
        <details><summary>来源位置</summary><pre>{JSON.stringify(evidence.locator, null, 2)}</pre></details>
      </article>)}
      {result.rule_results.length > 0 && <details>
        <summary>确定性比对 · {result.rule_results.length} 项</summary>
        <ul>{result.rule_results.map((rule, index) => <li key={index}>
          {ruleLabels[rule.kind]} · {rule.result === 'match' ? '一致' : '不一致'}
          {' · 主张 '}{rule.expected || '—'}{' / 证据 '}{rule.observed || '—'}
        </li>)}</ul>
      </details>}
    </>}
  </section>
}
