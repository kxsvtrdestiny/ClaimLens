import { useEffect, useState } from 'react'
import { Link } from 'react-router-dom'
import { loadDashboard } from '../api/dashboard'
import type { WorkbenchSummary } from '../api/dashboard'
import { errorMessage } from '../api/documents'

const metrics = [
  { key: 'material_count', name: '已导入材料', tone: 'blue' },
  { key: 'audit_count', name: '外部审查报告', tone: 'blue' },
  { key: 'claim_count', name: '主张总数', tone: 'blue' },
  { key: 'pending_count', name: '待核实主张', tone: 'amber' },
  { key: 'contradicted_count', name: '矛盾主张', tone: 'rose' },
] as const

const dateFormat = new Intl.DateTimeFormat('zh-CN', { dateStyle: 'medium', timeStyle: 'short' })

export function Dashboard() {
  const [summary, setSummary] = useState<WorkbenchSummary | null>(null)
  const [error, setError] = useState('')

  useEffect(() => {
    const controller = new AbortController()
    loadDashboard(controller.signal).then(setSummary).catch(reason => {
      if (!controller.signal.aborted) setError(errorMessage(reason))
    })
    return () => controller.abort()
  }, [])

  return <>
    <div className="heading workspace-heading">
      <div><h1>工作台总览</h1><p>查看材料、审查结果和仍需确认的主张。</p></div>
      <Link className="button-link" to="/review">开始外部审查 <span aria-hidden="true">↗</span></Link>
    </div>
    {error && <p className="error" role="alert">{error}</p>}
    {!summary && !error && <p role="status">正在读取总览…</p>}
    {summary && <>
      <dl className="metric-grid" aria-label="工作台统计">
        {metrics.map(metric => <div className="panel metric" data-tone={metric.tone} key={metric.key}>
          <dt>{metric.name}</dt><dd>{summary[metric.key].toLocaleString('zh-CN')}</dd>
        </div>)}
      </dl>
      <div className="dashboard-grid">
        <section className="panel" aria-label="最近报告">
          <div className="table-head"><h2>最近报告</h2></div>
          {summary.recent_reports.length === 0 && <p className="empty">暂无已保存的写作或审查报告。</p>}
          {summary.recent_reports.map(item => <Link to={`/reports/${item.id}`} className="recent-report" key={item.id}>
            <span className="report-kind" data-kind={item.kind}>{item.kind === 'audit' ? '外部审查' : '基于材料生成'}</span>
            <span className="recent-title"><strong>{item.title}</strong><small>{dateFormat.format(new Date(item.created_at))}</small></span>
            <span className="recent-count">{item.claim_count} 条主张
              {item.contradicted_count > 0 && <span> · {item.contradicted_count} 条矛盾</span>}
              {item.pending_count > 0 && <span> · {item.pending_count} 条待核实</span>}
            </span>
            <span aria-hidden="true" className="recent-arrow">→</span>
          </Link>)}
        </section>
        <aside className="panel workspace-actions">
          <h2>工作区</h2>
          <Link to="/documents"><strong>材料库</strong><span>导入文件或查看版本 <span aria-hidden="true">→</span></span></Link>
          <Link to="/write"><strong>基于材料生成</strong><span>基于所选材料生成报告 <span aria-hidden="true">→</span></span></Link>
          <Link to="/claims"><strong>主张提取</strong><span>拆分文本中的事实主张 <span aria-hidden="true">→</span></span></Link>
        </aside>
      </div>
    </>}
  </>
}
