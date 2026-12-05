import { useEffect, useRef, useState } from 'react'
import { Link, useLocation, useParams } from 'react-router-dom'
import { errorMessage, listDocuments, loadDocument, uploadDocument } from '../api/documents'
import type { Material } from '../types/documents'

import { EvidenceLocation } from '../components/EvidenceLocation'
import { formatSize } from '../utils/evidence'
import { Versions } from './Versions'

export function Materials() {
  const input = useRef<HTMLInputElement>(null)
  const [documents, setDocuments] = useState<Material[] | null>(null)
  const [listError, setListError] = useState('')
  const [uploadError, setUploadError] = useState('')
  const [notice, setNotice] = useState('')
  const [busy, setBusy] = useState(false)
  const [revision, setRevision] = useState(0)

  useEffect(() => {
    const controller = new AbortController()
    listDocuments(controller.signal).then(setDocuments).catch(error => {
      if (!controller.signal.aborted) setListError(errorMessage(error))
    })
    return () => controller.abort()
  }, [revision])

  async function importFile(file: File) {
    setBusy(true)
    setUploadError('')
    setNotice('')
    try {
      const result = await uploadDocument(file)
      setNotice(result.duplicate
        ? `内容已导入，可查看「${result.document.filename}」的证据。`
        : `已导入「${result.document.filename}」。`)
      setListError('')
      setRevision(value => value + 1)
    } catch (error) {
      setUploadError(errorMessage(error))
    } finally {
      setBusy(false)
    }
  }

  const [search, setSearch] = useState('')
  const [format, setFormat] = useState('')
  const matching = documents?.filter(item =>
    (!format || item.file_type === format) &&
    item.filename.toLocaleLowerCase().includes(search.trim().toLocaleLowerCase()),
  )

  return <>
    <div className="heading">
      <div><h1>材料库</h1><p>导入原始材料，查看带来源位置的证据片段。</p></div>
      <button disabled={busy} onClick={() => input.current?.click()}>{busy ? '正在解析…' : '＋ 导入材料'}</button>
      <input ref={input} hidden type="file" accept=".pdf,.docx,.csv,.txt" onChange={event => {
        const file = event.currentTarget.files?.[0]
        event.currentTarget.value = ''
        if (file) void importFile(file)
      }} />
    </div>
    {notice && <p role="status" className="notice">{notice}</p>}
    {uploadError && <p role="alert" className="error">{uploadError}</p>}
    {listError && <p role="alert" className="error">{listError}</p>}
    <section className="panel material-library" aria-label="已导入材料">
      <div className="library-toolbar">
        <label>查找材料<input type="search" value={search} placeholder="输入文件名"
          onChange={event => setSearch(event.target.value)} /></label>
        <label>文件格式<select value={format} onChange={event => setFormat(event.target.value)}>
          <option value="">全部格式</option>
          {['pdf', 'docx', 'csv', 'txt'].map(value => <option key={value} value={value}>{value.toUpperCase()}</option>)}
        </select></label>
        <span className="hash">{matching?.length ?? 0} 份材料</span>
      </div>
      {!documents && !listError && <p className="empty" role="status">正在加载材料…</p>}
      {documents?.length === 0 && <p className="empty">暂无材料。导入一个文件即可开始。</p>}
      {documents && documents.length > 0 && !matching?.length && <p className="empty">没有匹配的材料。</p>}
      {!!matching?.length && <div className="library-columns" aria-hidden="true"><span>文件</span><span>大小</span><span>当前版本</span><span>解析状态</span></div>}
      {matching?.map(document => <Link className="material library-row" key={document.id} to={`/documents/${document.id}`}>
        <span className="material-name"><span className="format">{document.file_type.toUpperCase()}</span><strong>{document.filename}</strong></span>
        <span>{formatSize(document.size_bytes)}</span>
        <span>版本 {document.current_version}</span>
        <span className="status-pill" data-status="supported">已解析</span>
      </Link>)}
    </section>
  </>
}

export function MaterialDetail() {
  const { id = '' } = useParams()
  const location = useLocation()
  return <Detail key={location.key} id={id} />
}

function Detail({ id }: { id: string }) {
  const [result, setResult] = useState<Awaited<ReturnType<typeof loadDocument>> | null>(null)
  const [revision, setRevision] = useState(0)
  const [message, setMessage] = useState('')

  useEffect(() => {
    const controller = new AbortController()
    loadDocument(id, controller.signal).then(setResult).catch(error => {
      if (!controller.signal.aborted) setMessage(errorMessage(error))
    })
    return () => controller.abort()
  }, [id, revision])

  return <>
    <Link to="/documents" className="back">← 返回材料库</Link>
    {message && <p role="alert" className="error">{message}</p>}
    {!result && !message && <p role="status">正在加载证据…</p>}
    {result && <>
      <div className="heading"><div>
        <h1>{result.document.filename}</h1>
        <p>版本 {result.document.current_version} · {result.evidence.filter(item => item.document_version === result.document.current_version).length} 条证据</p>
        <p className="hash">SHA-256 <code>{result.document.content_hash}</code></p>
      </div></div>
      <Versions document={result.document} onUpdated={() => setRevision(value => value + 1)} />
      <section className="panel" aria-label="证据片段">
        {result.evidence.filter(item => item.document_version === result.document.current_version).map(item => <article className="fragment" key={item.evidence_id}>
          <pre>{item.content}</pre>
          <EvidenceLocation locator={item.locator} />
        </article>)}
      </section>
    </>}
  </>
}
