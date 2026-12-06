import { lazy, Suspense } from 'react'
import { BrowserRouter, Link, NavLink, Navigate, Route, Routes } from 'react-router-dom'
import { Dashboard } from './pages/Dashboard'
import { Claims } from './pages/Claims'
import { MaterialDetail, Materials } from './pages/Materials'
import { ReportDetail, ReportForm } from './pages/Reports'

const Lineage = lazy(() => import('./pages/Lineage'))

export default function App() {
  return <BrowserRouter>
    <header><nav aria-label="主导航">
      <Link to="/" className="brand"><span aria-hidden="true">CL</span> ClaimLens</Link>
      <div className="nav-links">
        <NavLink to="/" end>总览</NavLink>
        <NavLink to="/documents">材料库</NavLink>
        <NavLink to="/claims">主张提取</NavLink>
        <NavLink to="/write">基于材料生成</NavLink>
        <NavLink to="/review">外部审查</NavLink>
      </div>
    </nav></header>
    <main>
      <Routes>
        <Route path="/" element={<Dashboard />} />
        <Route path="/documents" element={<Materials />} />
        <Route path="/claims" element={<Claims />} />
        <Route path="/write" element={<ReportForm key="generation" kind="generation" />} />
        <Route path="/review" element={<ReportForm key="audit" kind="audit" />} />
        <Route path="/reports/:id" element={<ReportDetail />} />
        <Route path="/lineage/:id" element={<Suspense fallback={<p role="status">正在加载来源谱系…</p>}><Lineage /></Suspense>} />
        <Route path="/documents/:id" element={<MaterialDetail />} />
        <Route path="*" element={<Navigate to="/" replace />} />
      </Routes>
    </main>
  </BrowserRouter>
}
