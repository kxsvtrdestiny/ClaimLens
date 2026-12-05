import { BrowserRouter, Link, Navigate, Route, Routes } from 'react-router-dom'
import { Claims } from './pages/Claims'
import { MaterialDetail, Materials } from './pages/Materials'

export default function App() {
  return <BrowserRouter>
    <header><nav aria-label="主导航"><Link to="/" className="brand"><span aria-hidden="true">CL</span> ClaimLens</Link><Link className="nav-link" to="/claims">主张提取</Link></nav></header>
    <main>
      <Routes>
        <Route path="/" element={<Materials />} />
        <Route path="/claims" element={<Claims />} />
        <Route path="/documents/:id" element={<MaterialDetail />} />
        <Route path="*" element={<Navigate to="/" replace />} />
      </Routes>
    </main>
  </BrowserRouter>
}
