import { EvidenceLocation } from '../components/EvidenceLocation'
import { useEffect, useMemo, useState } from 'react'
import type { FormEvent } from 'react'
import { Link, useParams } from 'react-router-dom'
import { Background, Controls, MarkerType, Position, ReactFlow } from '@xyflow/react'
import type { Edge, Node } from '@xyflow/react'
import '@xyflow/react/dist/style.css'
import { errorMessage } from '../api/documents'
import { addDependency, loadLineage } from '../api/lineage'
import type { Graph } from '../api/lineage'
import { verificationLabels } from '../api/verification'
import { ClaimVerification } from './ClaimVerification'

const edgeLabels: Record<string, string> = {
  DERIVED_FROM: '源自', PARAPHRASES: '改写', SYNTHESIZED_FROM: '综合',
  EXTERNAL_REFERENCE: '外部引用', DIRECTLY_SUPPORTS: '支持',
  PARTIALLY_SUPPORTS: '部分支持', CONTRADICTS: '矛盾', CITED_IN_AUDIT: '核验引用',
}

function layout(graph: Graph, selected: string): { nodes: Node[]; edges: Edge[] } {
  const outgoing = new Map(graph.nodes.map(item => [item.id, [] as string[]]))
  const indegree = new Map(graph.nodes.map(item => [item.id, 0]))
  const depth = new Map(graph.nodes.map(item => [item.id, item.kind === 'claim' ? 1 : 0]))
  for (const edge of graph.edges) {
    outgoing.get(edge.source)?.push(edge.target)
    indegree.set(edge.target, (indegree.get(edge.target) ?? 0) + 1)
  }
  const queue = [...indegree].filter(([, count]) => count === 0).map(([id]) => id)
  for (let index = 0; index < queue.length; index++) {
    const id = queue[index]
    for (const next of outgoing.get(id) ?? []) {
      depth.set(next, Math.max(depth.get(next) ?? 0, (depth.get(id) ?? 0) + 1))
      const count = (indegree.get(next) ?? 1) - 1
      indegree.set(next, count)
      if (count === 0) queue.push(next)
    }
  }
  const columnRows = new Map<number, number>()
  return {
    nodes: graph.nodes.map(item => {
      const column = depth.get(item.id) ?? 0
      const row = columnRows.get(column) ?? 0
      columnRows.set(column, row + 1)
      return {
        id: item.id,
        data: { label: (item.filename ? item.filename + ' · ' : '') + (
          item.label.length > 48 ? item.label.slice(0, 48) + '…' : item.label
        ) },
        position: { x: column * 280, y: row * 125 },
        sourcePosition: Position.Right,
        targetPosition: Position.Left,
        draggable: false,
        selectable: false,
        className: `lineage-node lineage-${item.kind}${selected === item.id ? ' lineage-selected' : ''}`,
      }
    }),
    edges: graph.edges.map(item => ({
      id: item.id,
      source: item.source,
      target: item.target,
      label: edgeLabels[item.relation] ?? item.relation,
      markerEnd: { type: MarkerType.ArrowClosed, color: item.relation === 'CONTRADICTS' ? '#b43c42' : '#526fa7' },
      style: item.relation === 'CONTRADICTS' ? { stroke: '#b43c42' } : undefined,
    })),
  }
}

export default function Lineage() {
  const { id = '' } = useParams()
  return <LineagePage key={id} id={id} />
}

function LineagePage({ id }: { id: string }) {
  const [graph, setGraph] = useState<Graph | null>(null)
  const [selected, setSelected] = useState('claim:' + id)
  const [error, setError] = useState('')
  const [upstream, setUpstream] = useState('')
  const [rationale, setRationale] = useState('')
  const [busy, setBusy] = useState(false)
  const [revision, setRevision] = useState(0)

  useEffect(() => {
    const control = new AbortController()
    loadLineage(id, control.signal).then(setGraph).catch(reason => {
      if (!control.signal.aborted) setError(errorMessage(reason))
    })
    return () => control.abort()
  }, [id, revision])

  const flow = useMemo(() => graph && layout(graph, selected), [graph, selected])
  const node = graph?.nodes.find(item => item.id === selected)
  const edges = graph?.edges.filter(edge => edge.source === selected || edge.target === selected) ?? []
  const filenames = new Map(
    graph?.nodes.flatMap(item => item.evidence && item.filename ? [[item.evidence.document_id, item.filename] as const] : []),
  )

  async function attach(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    setBusy(true)
    setError('')
    try {
      await addDependency(id, upstream.trim(), rationale.trim())
      setUpstream('')
      setRationale('')
      setRevision(value => value + 1)
    } catch (reason) {
      setError(errorMessage(reason))
    } finally {
      setBusy(false)
    }
  }

  return <>
    <div className="heading workspace-heading">
      <div><h1>来源谱系</h1><p>从证据或上游主张出发，查看来源、推导与核验记录。</p></div>
    </div>
    {error && <p className="error" role="alert">{error}</p>}
    {!flow && !error && <p role="status">正在加载来源…</p>}
    {flow && <div className="lineage-key" aria-label="图例">
      <span><i className="key-swatch evidence-swatch" />证据</span>
      <span><i className="key-swatch" />主张</span>
      <span>箭头指向下游</span>
    </div>}
    {flow && <div className="lineage-layout">
      <section className="panel lineage-canvas" aria-label="来源有向图">
        <ReactFlow key={id + ':' + revision} {...flow} fitView nodesConnectable={false}
          onNodeClick={(_, item) => setSelected(item.id)} minZoom={0.1}>
          <Background />
          <Controls showInteractive={false} />
        </ReactFlow>
      </section>
      <section className="panel lineage-details">
        <label>查看节点
          <select value={selected} onChange={event => setSelected(event.target.value)}>
            {graph?.nodes.map(item => <option key={item.id} value={item.id}>{item.label}</option>)}
          </select>
        </label>
        {node?.claim && <>
          <h2>{node.claim.text}</h2>
          <p>{verificationLabels[node.claim.verification_status]}</p>
          <p>{node.claim.source_rationale}</p>
          <p className="hash">主张 ID <code>{node.claim.id}</code></p>
          {node.report_available && <Link to={`/reports/${node.claim.report_id}`}>打开报告</Link>}
          <ClaimVerification key={node.claim.id} claimId={node.claim.id}
            status={node.claim.verification_status} filenames={filenames}
            onVerified={() => setRevision(value => value + 1)} />
        </>}
        {node?.evidence && <>
          <h2>{node.filename} · 版本 {node.evidence.document_version}</h2>
          <pre>{node.evidence.content}</pre>
          <EvidenceLocation locator={node.evidence.locator} />
          <Link to={`/documents/${node.evidence.document_id}`}>查看材料版本</Link>
        </>}
        {edges.length > 0 && <details>
          <summary>关联依据 · {edges.length}</summary>
          <ul>{edges.map(edge => <li className="report-evidence" key={edge.id}>
            <strong>{edgeLabels[edge.relation] ?? edge.relation}</strong>
            <p>{edge.rationale}</p>
          </li>)}</ul>
        </details>}
      </section>
    </div>}
    {graph && <section className="panel version-panel">
      <h2>记录上游主张</h2>
      <form className="dependency-form" onSubmit={attach}>
        <label>上游主张 ID<input value={upstream} onChange={e => setUpstream(e.target.value)} maxLength={64} required /></label>
        <label>推导依据<input value={rationale} onChange={e => setRationale(e.target.value)} maxLength={300} required /></label>
        <button disabled={busy || !upstream.trim() || !rationale.trim()}>保存关系</button>
      </form>
    </section>}
  </>
}
