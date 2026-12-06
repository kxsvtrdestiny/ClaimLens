import { EvidenceLocation } from '../components/EvidenceLocation'
import { useEffect, useRef, useState } from 'react'
import { Link } from 'react-router-dom'
import { errorMessage } from '../api/documents'
import { loadVerification, verificationLabels, verify } from '../api/verification'
import type { VerificationResult, VerificationStatus } from '../api/verification'

const ruleLabels = { number: '数值', unit: '单位', condition: '时间或次数' } as const
const dateFormat = new Intl.DateTimeFormat('zh-CN', { dateStyle: 'medium', timeStyle: 'short' })

const suggestions: Partial<Record<VerificationStatus, string>> = {
  partially_supported: '缩小表述范围，或为尚未得到支持的部分补充材料。',
  contradicted: '对照引用中的数值、单位或条件，修正主张或核对所选材料版本。',
  unsupported: '补充能直接证明这条主张的材料，或标注该细节尚无依据。',
  unverifiable: '补充适用条件或澄清证据冲突，再重新核验。',
  needs_reaudit: '先核对变更后的证据版本，再重新核验。',
}

export function ClaimVerification({ claimId, status, filenames, onVerified, automatic = false }: {
  claimId: string
  status: VerificationStatus
  filenames: Map<string, string>
  automatic?: boolean
  onVerified?: (result: VerificationResult) => void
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
  }, [claimId, status])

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
      onVerified?.(result)
    } catch (reason) {
      if (!controller.signal.aborted) setError(errorMessage(reason))
    } finally {
      if (!controller.signal.aborted) setBusy(false)
    }
  }

  const stale = status === 'needs_reaudit' && !fresh
  const latest = stale ? status : history[0]?.verification_status ?? status
  const result = history[selected]
  const suggestion = suggestions[stale ? latest : result?.verification_status ?? latest]
  return <section className="verification-panel" aria-label="证据核验">
    <div className="section-bar">
      <span className="status-pill" data-status={latest}>{verificationLabels[latest]}</span>
      {!automatic && <button type="button" disabled={busy || loading} onClick={() => void runVerification()}>
        {busy ? '正在核验…' : history.length ? '重新核验' : '核验此主张'}
      </button>}
    </div>
    {busy && <p role="status">正在比对材料与主张。</p>}
    {error && <p className="error" role="alert">{error}</p>}
    {stale && <p>材料或上游主张有变更，下方记录来自之前的核验。</p>}
    {suggestion && <p className="verification-suggestion"><strong>修改建议</strong>{suggestion}</p>}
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
        <EvidenceLocation locator={evidence.locator} />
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
