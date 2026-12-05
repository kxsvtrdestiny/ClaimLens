import { EvidenceLocation } from '../components/EvidenceLocation'
import { useEffect, useRef, useState } from 'react'
import { Link } from 'react-router-dom'
import { errorMessage } from '../api/documents'
import { loadChanges, loadVersions, updateVersion } from '../api/lineage'
import type { Changes, Version } from '../api/lineage'
import { verificationLabels } from '../api/verification'
import type { Evidence, Material } from '../types/documents'

const changeNames = { added: '新增', deleted: '删除', modified: '修改' } as const
const formatDate = new Intl.DateTimeFormat('zh-CN', { dateStyle: 'medium', timeStyle: 'short' })

export function Versions({ document, onUpdated }: { document: Material; onUpdated: () => void }) {
  const input = useRef<HTMLInputElement>(null)
  const [versions, setVersions] = useState<Version[]>([])
  const [selected, setSelected] = useState(document.current_version)
  const [changes, setChanges] = useState<Changes | null>(null)
  const [preview, setPreview] = useState<Changes | null>(null)
  const [file, setFile] = useState<File | null>(null)
  const [summary, setSummary] = useState('')
  const [error, setError] = useState('')
  const [notice, setNotice] = useState('')
  const [busy, setBusy] = useState(false)
  const [revision, setRevision] = useState(0)

  useEffect(() => {
    const control = new AbortController()
    loadVersions(document.id, control.signal).then(setVersions).catch(reason => {
      if (!control.signal.aborted) setError(errorMessage(reason))
    })
    return () => control.abort()
  }, [document.id, revision])

  useEffect(() => {
    const control = new AbortController()
    loadChanges(document.id, selected, control.signal).then(setChanges).catch(reason => {
      if (!control.signal.aborted) setError(errorMessage(reason))
    })
    return () => control.abort()
  }, [document.id, selected, revision])

  async function submit(dryRun: boolean) {
    if (!file) return
    setBusy(true)
    setError('')
    setNotice('')
    try {
      const result = await updateVersion(document.id, file, dryRun, summary)
      if (dryRun) {
        setPreview(result)
      } else {
        setPreview(null)
        setFile(null)
        setSummary('')
        setSelected(result.version.version_number)
        setRevision(current => current + 1)
        setNotice(result.identical ? '内容与当前版本一致。' : `已保存版本 ${result.version.version_number}。`)
        onUpdated()
      }
    } catch (reason) {
      setError(errorMessage(reason))
    } finally {
      setBusy(false)
    }
  }

  return <section className="panel version-panel" aria-label="材料版本">
    <div className="section-bar">
      <h2>材料版本</h2>
      <button type="button" className="secondary" disabled={busy} onClick={() => input.current?.click()}>选择新版文件</button>
      <input ref={input} type="file" accept={'.' + document.file_type} hidden
        onChange={event => {
          const value = event.currentTarget.files?.[0]
          event.currentTarget.value = ''
          if (value) {
            setFile(value)
            setPreview(null)
            setNotice('')
            setError('')
          }
        }} />
    </div>
    {file && <div className="version-upload">
      <strong>{file.name}</strong>
      <label>变更说明（可选）<input value={summary} maxLength={300} disabled={busy}
        onChange={event => setSummary(event.target.value)} /></label>
      <div className="version-actions">
        <button type="button" className="secondary" disabled={busy} onClick={() => void submit(true)}>预览差异</button>
        <button type="button" disabled={busy} onClick={() => void submit(false)}>保存新版本</button>
        <button type="button" className="secondary" disabled={busy} onClick={() => {
          setFile(null)
          setPreview(null)
          setSummary('')
        }}>取消</button>
      </div>
    </div>}
    {notice && <p className="notice" role="status">{notice}</p>}
    {error && <p className="error" role="alert">{error}</p>}
    {preview && <div className="version-preview">
      <h3>差异预览</h3><VersionDiff result={preview} />
    </div>}
    <label className="version-select">查看版本
      <select value={selected} onChange={event => setSelected(Number(event.target.value))}>
        {versions.map(item => <option key={item.id} value={item.version_number}>
          版本 {item.version_number} · {formatDate.format(new Date(item.created_at))}
        </option>)}
      </select>
    </label>
    {changes?.version.version_number === selected && <>
      <p className="hash">SHA-256 <code>{changes.version.content_hash}</code></p>
      {changes.version.change_summary && <p>{changes.version.change_summary}</p>}
      <VersionDiff result={changes} />
    </>}
  </section>
}

function EvidenceLine({ item }: { item: Evidence }) {
  return <div>
    <pre>{item.content}</pre>
    <small>版本 {item.document_version}</small><EvidenceLocation locator={item.locator} />
  </div>
}

function VersionDiff({ result }: { result: Changes }) {
  return <div className="version-diff">
    {result.identical ? <p>内容与当前版本一致。</p>
      : <p>{result.changes.length} 处证据变化 · {result.affected.length} 条受影响主张</p>}
    {result.changes.length > 0 && <details>
      <summary>查看证据差异</summary>
      {result.changes.map(change => <article className="report-evidence" key={change.before?.evidence_id ?? change.after?.evidence_id}>
        <strong>{changeNames[change.kind]}</strong>
        <div className="diff-grid">
          {change.before && <EvidenceLine item={change.before} />}
          {change.after && <EvidenceLine item={change.after} />}
        </div>
      </article>)}
    </details>}
    {result.affected.length > 0 && <details>
      <summary>查看受影响主张</summary>
      <ul>{result.affected.map(item => <li className="report-evidence" key={item.claim.id}>
        <Link to={`/lineage/${item.claim.id}`}>{item.claim.text}</Link>
        {' · '}{verificationLabels[item.claim.verification_status]}
        <p>{item.evidence_ids.length ? '直接依赖变更证据' : '上游主张受影响'}</p>
      </li>)}</ul>
    </details>}
  </div>
}
