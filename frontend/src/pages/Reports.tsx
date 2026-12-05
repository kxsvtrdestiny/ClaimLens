import { useEffect, useRef, useState } from 'react'
import type { FormEvent } from 'react'
import { Link, useNavigate, useParams } from 'react-router-dom'
import { errorMessage, listDocuments } from '../api/documents'
import { getReport, startReport } from '../api/reports'
import type { Report, ReportKind } from '../api/reports'
import type { Material } from '../types/documents'
import { ClaimVerification } from './ClaimVerification'
import { sourceLabels } from './Claims'

export function ReportForm({ kind }: { kind: ReportKind }) {
  const generation = kind === 'generation'
  const title = generation ? 'AI 写作' : '外部文本审查'
  const [text, setText] = useState('')
  const picker = useRef<HTMLInputElement>(null)
  const [file, setFile] = useState<File | null>(null)
  const [selected, setSelected] = useState<string[]>([])
  const [materials, setMaterials] = useState<Material[]>([])
  const [loading, setLoading] = useState(true)
  const [materialsError, setMaterialsError] = useState('')
  const [error, setError] = useState('')
  const [busy, setBusy] = useState(false)
  const navigate = useNavigate()

  useEffect(() => {
    const controller = new AbortController()
    listDocuments(controller.signal).then(setMaterials).catch(reason => {
      if (!controller.signal.aborted) setMaterialsError(errorMessage(reason))
    }).finally(() => {
      if (!controller.signal.aborted) setLoading(false)
    })
    return () => controller.abort()
  }, [])

  async function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    setBusy(true)
    setError('')
    try {
      const result = await startReport(kind, text, selected, file)
      navigate(`/reports/${result.report.report_id}`)
    } catch (reason) {
      setError(errorMessage(reason))
    } finally {
      setBusy(false)
    }
  }

  return <>
    <div className="heading workspace-heading">
      <div>
        <h1>{title}</h1>
        <p>{generation ? '选择材料和写作要求，生成可追溯的报告。' : '导入外部文本，对照参考材料核验其中的主张。'}</p>
      </div>
    </div>
    <form className="review-form" onSubmit={submit}>
      <section className="panel review-input" aria-label={generation ? '写作任务' : '待审查文本'}>
        <div className="section-bar">
          <label htmlFor="report-text">{generation ? '写作任务' : '待审查文本'}</label>
          {!generation && <>
            <button type="button" className="secondary import-button" disabled={busy}
              onClick={() => picker.current?.click()}>↑ 导入 TXT / DOCX</button>
            <input ref={picker} type="file" accept=".txt,.docx" hidden
              onChange={event => {
                const next = event.currentTarget.files?.[0]
                event.currentTarget.value = ''
                if (next) setFile(next)
              }} />
          </>}
        </div>
        {file ? <div className="selected-file">
          <span aria-hidden="true" className="format">{file.name.split('.').pop()?.toUpperCase()}</span>
          <strong>{file.name}</strong>
          <button type="button" className="secondary" disabled={busy} onClick={() => setFile(null)}>移除</button>
        </div> : <textarea id="report-text" rows={10} maxLength={generation ? 4000 : 12000}
          value={text} disabled={busy} required
          placeholder={generation ? '例如：根据所选材料总结本月申请数量。' : '在此粘贴要审查的内容…'}
          onChange={event => setText(event.target.value)} />}
        {!file && <p className="text-count">{text.length.toLocaleString()} / {generation ? '4,000' : '12,000'}</p>}
        {error && <p role="alert" className="error">{error}</p>}
      </section>
      <aside className="panel review-sidebar">
        <fieldset disabled={busy}>
          <legend>{generation ? '写作材料' : '参考材料'}</legend>
          <p className="material-count">{generation ? '至少选一份' : '可选'} · 已选 {selected.length} 份</p>
          {loading && <p role="status">正在读取材料…</p>}
          {!loading && !materialsError && materials.length === 0 && <p>暂无材料。<Link to="/">前往材料库</Link></p>}
          {materialsError && <p role="alert" className="error">{materialsError}</p>}
          <div className="material-options">
            {materials.map(material => <label className="material-option" key={material.id}>
              <input type="checkbox" checked={selected.includes(material.id)}
                disabled={selected.length >= 50 && !selected.includes(material.id)}
                onChange={event => {
                  const checked = event.currentTarget.checked
                  setSelected(ids => checked ? [...ids, material.id] : ids.filter(id => id !== material.id))
                }} />
              <span><strong>{material.filename}</strong><small>版本 {material.current_version}</small></span>
            </label>)}
          </div>
        </fieldset>
        <div className="review-submit">
          <button disabled={busy || (!file && !text.trim()) || (generation && selected.length === 0)}>
            {busy ? '正在处理…' : generation ? '生成报告' : '开始审查'}
          </button>
          <p>提交时会把输入内容和匹配的证据节选发送到配置的模型服务。</p>
        </div>
      </aside>
    </form>
  </>
}

export function ReportDetail() {
  const { id = '' } = useParams()
  return <LoadedReport key={id} id={id} />
}

function LoadedReport({ id }: { id: string }) {
  const [report, setReport] = useState<Report | null>(null)
  const [error, setError] = useState('')
  const [selected, setSelected] = useState(0)

  useEffect(() => {
    const controller = new AbortController()
    getReport(id, controller.signal).then(setReport).catch(reason => {
      if (!controller.signal.aborted) setError(errorMessage(reason))
    })
    return () => controller.abort()
  }, [id])

  if (error) return <p className="error" role="alert">{error}</p>
  if (!report) return <p role="status">正在读取报告…</p>
  const generation = report.kind === 'generation'
  const claim = report.claims[selected]
  const filenames = new Map(report.material_versions.map(item => [item.document_id, item.filename]))
  return <>
    <Link className="back" to={generation ? '/write' : '/review'}>← {generation ? 'AI 写作' : '外部文本审查'}</Link>
    <div className="heading">
      <div><h1>{generation ? '写作报告' : '审查报告'}</h1>
        <p>{report.model} · {report.claims.length} 条主张</p>
      </div>
    </div>
    <div className="report-layout">
      <section className="panel fragment report-text">
        <h2>{generation ? '生成正文' : report.input_filename ?? '审查原文'}</h2>
        <pre>{report.text}</pre>
        {report.material_versions.length > 0 && <details>
          <summary>材料版本 · {report.material_versions.length}</summary>
          <ul>{report.material_versions.map(item => <li key={item.version_id}>
            <Link to={`/documents/${item.document_id}`}>{item.filename}</Link> · 版本 {item.document_version}
          </li>)}</ul>
        </details>}
        {report.generation_evidence.length > 0 && <details>
          <summary>提交给模型的证据 · {report.generation_evidence.length}</summary>
          {report.generation_evidence.map(item => <article className="report-evidence" key={item.evidence_id}>
            <Link to={`/documents/${item.document_id}`}>{filenames.get(item.document_id) ?? item.document_id}</Link>
            <pre>{item.excerpt}</pre>
            <pre>{JSON.stringify(item.locator, null, 2)}</pre>
          </article>)}
        </details>}
      </section>
      <section className="panel fragment claim-result">
        <h2>主张与来源</h2>
        {!claim && <p>未提取到事实主张。</p>}
        {claim && <>
          <label htmlFor="report-claim">选择主张</label>
          <select id="report-claim" value={selected} onChange={event => setSelected(Number(event.target.value))}>
            {report.claims.map((item, index) => <option value={index} key={item.id}>{item.text}</option>)}
          </select>
          <p><strong>{claim.text}</strong></p>
          <p>{sourceLabels[claim.source_type]}{claim.needs_human_review && ' · 来源待人工确认'}</p>
          <p>原文摘录：{claim.source_quote}</p>
          <p>分类依据：{claim.source_rationale}</p>
          <Link to={`/lineage/${claim.id}`}>查看来源谱系</Link>
          <ClaimVerification key={claim.id} claimId={claim.id}
            status={claim.verification_status} filenames={filenames} />
          {claim.relations.length === 0 && <p>暂无已关联的证据。</p>}
          {claim.relations.map(({ id: relationId, evidence }) => <article className="report-evidence" key={relationId}>
            <Link to={`/documents/${evidence.document_id}`}>
              {filenames.get(evidence.document_id) ?? evidence.document_id}
            </Link> · 版本 {evidence.document_version}
            <pre>{evidence.content}</pre>
            <pre>{JSON.stringify(evidence.locator, null, 2)}</pre>
          </article>)}
        </>}
      </section>
    </div>
  </>
}
