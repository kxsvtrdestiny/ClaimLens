import { EvidenceLocation } from '../components/EvidenceLocation'
import { useEffect, useState } from 'react'
import type { FormEvent } from 'react'
import { Link } from 'react-router-dom'
import { extractClaims } from '../api/claims'
import type { Claim, Extraction } from '../api/claims'
import { errorMessage, listDocuments } from '../api/documents'
import type { Material } from '../types/documents'

export const sourceLabels: Record<Claim['source_type'], string> = {
  direct: '直接来源',
  paraphrased: '改写',
  synthesized: '综合',
  inferred: '推导',
  external: '外部引用',
  model_generated: '来源未建立',
}

export function Claims() {
  const [text, setText] = useState('')
  const [materials, setMaterials] = useState<Material[]>([])
  const [selected, setSelected] = useState<string[]>([])
  const [result, setResult] = useState<Extraction | null>(null)
  const [error, setError] = useState('')
  const [materialsError, setMaterialsError] = useState('')
  const [busy, setBusy] = useState(false)

  useEffect(() => {
    const controller = new AbortController()
    listDocuments(controller.signal).then(setMaterials).catch(reason => {
      if (!controller.signal.aborted) setMaterialsError(errorMessage(reason))
    })
    return () => controller.abort()
  }, [])

  async function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    setBusy(true)
    setResult(null)
    setError('')
    try {
      setResult(await extractClaims(text, selected))
    } catch (reason) {
      setError(errorMessage(reason))
    } finally {
      setBusy(false)
    }
  }

  return <>
    <div className="heading"><div>
      <h1>主张提取</h1>
      <p>拆分可独立核验的主张，并在所选材料中查找可能的来源。</p>
    </div></div>
    <form className="panel claim-form" onSubmit={submit}>
      <label htmlFor="claim-text">待提取文本</label>
      <textarea id="claim-text" rows={6} maxLength={12000} value={text} disabled={busy}
        onChange={event => setText(event.target.value)} required />
      <fieldset disabled={busy}>
        <legend>选择检索材料（可选）</legend>
        {materials.map(material => <label className="claim-material" key={material.id}>
          <input type="checkbox" checked={selected.includes(material.id)}
            disabled={selected.length >= 50 && !selected.includes(material.id)}
            onChange={event => {
              const checked = event.currentTarget.checked
              setSelected(ids => checked ? [...ids, material.id] : ids.filter(id => id !== material.id))
            }} />
          {material.filename}
        </label>)}
        {materialsError && <p className="error" role="alert">{materialsError}</p>}
      </fieldset>
      <p className="hash">提交会将输入文本和匹配的证据片段发送给配置的 DeepSeek 服务。</p>
      <button disabled={busy || !text.trim()}>{busy ? '正在提取…' : '提取主张'}</button>
    </form>
    {error && <p className="error" role="alert">{error}</p>}
    {result && <section className="panel" aria-label="主张结果">
      <div className="table-head"><strong>提取结果 · {result.claims.length} 条</strong></div>
      {result.claims.length === 0 && <p className="empty">未提取到事实主张。</p>}
      {result.claims.map(claim => <article className="fragment claim-result" key={claim.id}>
        <h2>{claim.text}</h2>
        <Link to={`/lineage/${claim.id}`}>查看来源谱系</Link>
        <p>{claim.claim_type} · {sourceLabels[claim.source_type]} · 待核验
          {claim.needs_human_review ? ' · 来源待人工确认' : ''}</p>
        <p>原文摘录：{claim.source_quote}</p>
        <p>分类依据：{claim.source_rationale}</p>
        {claim.entities.length > 0 && <p>实体：{claim.entities.join('、')}</p>}
        {claim.quantities.length > 0 && <p>数值：{claim.quantities.map(
          quantity => [quantity.value, quantity.unit].filter(Boolean).join(' '),
        ).join('、')}</p>}
        {claim.conditions.length > 0 && <p>条件：{claim.conditions.join('、')}</p>}
        {claim.candidates.length > 0 && <details>
          <summary>检索候选 · {claim.candidates.length} 条</summary>
          <ul>{claim.candidates.map(item => <li key={item.evidence_id}>
            <Link className="back" to={`/documents/${item.document_id}`}>查看原始材料</Link>
            <pre>{item.content}</pre>
            <EvidenceLocation locator={item.locator} />
          </li>)}</ul>
        </details>}
      </article>)}
    </section>}
  </>
}
