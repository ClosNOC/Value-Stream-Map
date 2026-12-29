import { StrictMode } from 'react'
import { createRoot } from 'react-dom/client'
import './index.css'
import { unlock } from './api'
import App from './App.tsx'
import { applyPaper, savedPaper } from './paper'

applyPaper(savedPaper())

function Closed() {
  return (
    <main className="page welcome">
      <h1>Please open it from its start file</h1>
      <p className="lede">This page only opens for the person who started the program. Double-click the start file again, and it opens in your browser.</p>
    </main>
  )
}

const root = createRoot(document.getElementById('root')!)
unlock().then((mine) => root.render(<StrictMode>{mine ? <App /> : <Closed />}</StrictMode>))
