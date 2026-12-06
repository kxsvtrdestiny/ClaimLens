import { EvidenceLocation } from '../components/EvidenceLocation'
import { useEffect, useRef, useState } from 'react'
import type { FormEvent } from 'react'
import { Link, useNavigate, useParams } from 'react-router-dom'
import { errorMessage, listDocuments } from '../api/documents'
import { reportProgress, retryReport, verificationLabels } from '../api/verification'
import type { ReportProgress, VerificationStatus } from '../api/verification'
import { getReport, startReport } from '../api/reports'
import type { Report, ReportKind } from '../api/reports'
import type { Material } from '../types/documents'
import { ClaimVerification } from './ClaimVerification'
import { sourceLabels } from './Claims'

export function ReportForm({ kind }: { kind: ReportKind }) {
  const generation = kind === 'generation'
  const title = generation ? '基于材料生成' : '外部文本审查'
  const [text, setText] = useState('')
  const picker = useRef<HTMLInputElement>(null)
  const [file, setFile] = useState<File | null>(null)
  const [selected, setSelected] = useState<string[]>([])
  const [materialFilter, setMaterialFilter] = useState('')
  const [materials, setMaterials] = useState<Material[]>([])
  const [loading, setLoading] = useState(true)
  const [materialsError, setMaterialsError] = useState('')
  const [error, setError] = useState('')
  const [busy, setBusy] = useState(false)
  const navigate = useNavigate()
  const visibleMaterials = materials.filter(item =>
    item.filename.toLocaleLowerCase().includes(materialFilter.trim().toLocaleLowerCase()),
  )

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
              onClick={() => picker.current?.click()}>↑ 导入 TXT / DOCX / PDF</button>
            <input ref={picker} type="file" accept=".txt,.docx,.pdf" hidden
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
        </div> : <textarea id="report-text" rows={10} maxLength={generation ? 4000 : 80000}
          value={text} disabled={busy} required
          placeholder={generation ? '例如：根据所选材料总结本月申请数量。' : '在此粘贴要审查的内容…'}
          onChange={event => setText(event.target.value)} />}
        {!file && <p className="text-count">{text.length.toLocaleString()} / {generation ? '4,000' : '80,000'}</p>}
        {error && <p role="alert" className="error">{error}</p>}
      </section>
      <aside className="panel review-sidebar">
        <fieldset disabled={busy}>
          <legend>{generation ? '写作材料' : '参考材料'}</legend>
          <p className="material-count">{generation ? '至少选一份' : '可选'} · 已选 {selected.length} 份</p>
          {loading && <p role="status">正在读取材料…</p>}
          {!loading && !materialsError && materials.length === 0 && <p>暂无材料。<Link to="/documents">前往材料库</Link></p>}
          {materialsError && <p role="alert" className="error">{materialsError}</p>}
          {materials.length > 0 && <label className="material-search">查找材料
            <input type="search" value={materialFilter} placeholder="按文件名筛选"
              onChange={event => setMaterialFilter(event.target.value)} />
          </label>}
          {materials.length > 0 && visibleMaterials.length === 0 && <p className="material-count">没有匹配的材料。</p>}
          <div className="material-options">
            {visibleMaterials.map(material => <label className="material-option" key={material.id}>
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
            {busy ? (generation ? '正在生成并提取主张…' : '正在提取主张…') : generation ? '生成报告' : '开始审查'}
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
  const [selected, setSelected] = useState('')
  const [claimSearch, setClaimSearch] = useState('')
  const [progress, setProgress] = useState<ReportProgress[] | null>(null)
  const [refresh, setRefresh] = useState(0)
  const [taskError, setTaskError] = useState('')
  const [retrying, setRetrying] = useState(false)
  const [statusFilter, setStatusFilter] = useState<VerificationStatus | ''>('')

  useEffect(() => {
    const controller = new AbortController()
    getReport(id, controller.signal).then(setReport).catch(reason => {
      if (!controller.signal.aborted) setError(errorMessage(reason))
    })
    return () => controller.abort()
  }, [id])

  useEffect(() => {
    const controller = new AbortController()
    let timer: ReturnType<typeof setTimeout> | undefined
    async function update() {
      try {
        const rows = await reportProgress(id, controller.signal)
        if (controller.signal.aborted) return
        setProgress(rows)
        setTaskError('')
        if (rows.some(item => item.task === 'queued' || item.task === 'running')) {
          timer = setTimeout(() => void update(), 1500)
        }
      } catch (reason) {
        if (!controller.signal.aborted) {
          setTaskError(errorMessage(reason))
          timer = setTimeout(() => void update(), 5000)
        }
      }
    }
    void update()
    return () => {
      controller.abort()
      clearTimeout(timer)
    }
  }, [id, refresh])

  async function retryRemaining() {
    setRetrying(true)
    setTaskError('')
    try {
      setProgress(await retryReport(id))
      setRefresh(value => value + 1)
    } catch (reason) {
      setTaskError(errorMessage(reason))
    } finally {
      setRetrying(false)
    }
  }

  if (error) return <p className="error" role="alert">{error}</p>
  if (!report) return <p role="status">正在读取报告…</p>
  const generation = report.kind === 'generation'
  const states = new Map(progress?.map(item => [item.id, item]))
  const claims = report.claims.map(item => ({
    ...item, verification_status: states.get(item.id)?.status ?? item.verification_status,
  }))
  const active = progress?.filter(item => item.task === 'queued' || item.task === 'running').length ?? 0
  const failed = progress?.filter(item => item.task === 'failed').length ?? 0
  const incomplete = claims.filter(item => ['pending', 'needs_reaudit'].includes(item.verification_status)).length
  const visible = claims.filter(item =>
    (!statusFilter || item.verification_status === statusFilter)
    && item.text.toLocaleLowerCase().includes(claimSearch.trim().toLocaleLowerCase()),
  )
  const claim = visible.find(item => item.id === selected) ?? visible[0]
  const filters = [...new Set(claims.map(item => item.verification_status))]
  if (statusFilter && !filters.includes(statusFilter)) filters.push(statusFilter)
  const exportUrl = '/api/v1/reports/' + encodeURIComponent(id) + '/export'
  const filenames = new Map(report.material_versions.map(item => [item.document_id, item.filename]))
  return <>
    <Link className="back" to={generation ? '/write' : '/review'}>← {generation ? '基于材料生成' : '外部文本审查'}</Link>
    <div className="heading">
      <div><h1>{generation ? '写作报告' : '审查报告'}</h1>
        <p>{report.model} · {report.claims.length} 条主张</p>
      </div>
      <div className="report-exports" aria-label="下载审计结果">
        <a className="button-link secondary" href={exportUrl + '?format=csv'} download>导出 CSV ↓</a>
        <a className="button-link secondary" href={exportUrl + '?format=json'} download>导出 JSON ↓</a>
      </div>
    </div>
    <section className="panel report-progress" aria-label="自动核验进度">
      <div className="section-bar">
        <strong>{active ? '正在自动核验' : '自动核验'} · {claims.length - incomplete} / {claims.length} 已完成</strong>
        {incomplete > 0 && active === 0 && progress && <button type="button" disabled={retrying}
          onClick={() => void retryRemaining()}>{failed ? '重试未完成核验' : '核验剩余主张'}</button>}
      </div>
      {claims.length > 0 && <progress value={claims.length - incomplete} max={claims.length} />}
      <p role="status">{active > 0 ? `${active} 条正在处理或排队，关闭页面后仍会继续。`
        : failed > 0 ? `${failed} 条核验失败。可重试，已完成记录会保留。` : ''}</p>
      {taskError && <p className="error" role="alert">{taskError}</p>}
    </section>
    <div className="report-layout long-report">
      <section className="panel fragment report-text">
        <h2>{generation ? '生成正文' : report.input_filename ?? '审查原文'}</h2>
        <pre className="report-body">{report.text}</pre>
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
            <EvidenceLocation locator={item.locator} />
          </article>)}
        </details>}
      </section>
      <section className="panel fragment claim-result">
        <h2>主张与来源</h2>
        {claims.length > 0 && <div className="claim-controls">
          <label className="claim-filter">查找主张<input type="search" value={claimSearch}
            onChange={event => setClaimSearch(event.target.value)} placeholder="输入文字或数字" /></label>
          <label className="claim-filter">核验状态
          <select value={statusFilter} onChange={event => setStatusFilter(event.target.value as VerificationStatus | '')}>
            <option value="">所有主张</option>
            {filters.map(status => <option value={status} key={status}>{verificationLabels[status]}</option>)}
          </select>
          </label>
        </div>}
        {visible.length > 0 && <div className="claim-picker" role="group" aria-label="选择主张">
          {visible.map(item => <button key={item.id} type="button" className="claim-choice"
            aria-pressed={claim?.id === item.id} onClick={() => setSelected(item.id)}>
            <span>{item.text}</span>
            <span className="status-pill" data-status={item.verification_status}>{verificationLabels[item.verification_status]}</span>
          </button>)}
        </div>}
        {!claim && <p>{(statusFilter || claimSearch) ? '没有匹配的主张。' : '未提取到事实主张。'}</p>}
        {claim && <>
          <h3 className="claim-detail-title">{claim.text}</h3>
          <p>{sourceLabels[claim.source_type]}{claim.needs_human_review && ' · 来源待人工确认'}</p>
          <p>原文摘录：{claim.source_quote}</p>
          <p>分类依据：{claim.source_rationale}</p>
          <Link to={`/lineage/${claim.id}`}>查看来源谱系</Link>
          {states.get(claim.id)?.error && <p className="error" role="alert">{states.get(claim.id)?.error}</p>}
          <ClaimVerification key={claim.id} claimId={claim.id} automatic
            status={claim.verification_status} filenames={filenames} />
          {claim.relations.length === 0 && <p>暂无已关联的证据。</p>}
          {claim.relations.map(({ id: relationId, evidence }) => <article className="report-evidence" key={relationId}>
            <Link to={`/documents/${evidence.document_id}`}>
              {filenames.get(evidence.document_id) ?? evidence.document_id}
            </Link> · 版本 {evidence.document_version}
            <pre>{evidence.content}</pre>
            <EvidenceLocation locator={evidence.locator} />
          </article>)}
        </>}
      </section>
    </div>
  </>
}
