import { useEffect, useState } from 'react'
import type { FormEvent } from 'react'
import { Link, useNavigate, useParams } from 'react-router-dom'
import { errorMessage, listDocuments } from '../api/documents'
import { getReport, startReport } from '../api/reports'
import type { Report, ReportKind } from '../api/reports'
import type { Material } from '../types/documents'
import { sourceLabels } from './Claims'

export function ReportForm({ kind }: { kind: ReportKind }) {
  const generation = kind === 'generation'
  const title = generation ? 'AI 写作' : '外部文本审查'
  const [text, setText] = useState('')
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
    <div className="heading"><h1>{title}</h1></div>
    <form className="panel claim-form" onSubmit={submit}>
      <label htmlFor="report-text">{generation ? '写作任务' : '粘贴待审查文本'}</label>
      <textarea id="report-text" rows={7} maxLength={generation ? 4000 : 12000}
        value={text} disabled={busy || !!file} required={!file}
        onChange={event => setText(event.target.value)} />
      {!generation && <label htmlFor="report-file">
        或导入 TXT / DOCX
        <input id="report-file" type="file" accept=".txt,.docx" disabled={busy}
          onChange={event => setFile(event.target.files?.[0] ?? null)} />
      </label>}
      {file && <button type="button" className="secondary" disabled={busy} onClick={() => {
        setFile(null)
        const input = document.getElementById('report-file') as HTMLInputElement
        input.value = ''
      }}>移除文件</button>}
      <fieldset disabled={busy}>
        <legend>{generation ? '选择写作材料（必选）' : '选择参考材料（可选）'}</legend>
        {loading && <p role="status">正在读取材料…</p>}
        {!loading && !materialsError && materials.length === 0 && <p>暂无材料。<Link to="/">前往材料库</Link></p>}
        {materialsError && <p role="alert" className="error">{materialsError}</p>}
        {materials.map(material => <label className="claim-material" key={material.id}>
          <input type="checkbox" checked={selected.includes(material.id)}
            disabled={selected.length >= 50 && !selected.includes(material.id)}
            onChange={event => {
              const checked = event.currentTarget.checked
              setSelected(ids => checked ? [...ids, material.id] : ids.filter(id => id !== material.id))
            }} />
          {material.filename} · 版本 {material.current_version}
        </label>)}
      </fieldset>
      <p className="hash">提交时会把输入内容和匹配的证据节选发送到配置的模型服务。</p>
      <button disabled={busy || (!file && !text.trim()) || (generation && selected.length === 0)}>
        {busy ? '正在处理…' : generation ? '生成报告' : '开始审查'}
      </button>
      {error && <p role="alert" className="error">{error}</p>}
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
        <p>{report.model} · {report.claims.length} 条待核验主张</p>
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
          <p>{sourceLabels[claim.source_type]} · 待核验{claim.needs_human_review && ' · 来源待人工确认'}</p>
          <p>原文摘录：{claim.source_quote}</p>
          <p>分类依据：{claim.source_rationale}</p>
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
