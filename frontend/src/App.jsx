import { useEffect, useState } from 'react'

function App() {
  const [health, setHealth] = useState(null)

  useEffect(() => {
    fetch('/api/health')
      .then((res) => res.json())
      .then((data) => setHealth(data.message))
      .catch(() => setHealth('Backend not connected'))
  }, [])

  return (
    <main className="min-h-screen bg-slate-950 text-slate-100 flex items-center justify-center p-6">
      <div className="max-w-md w-full rounded-2xl border border-slate-800 bg-slate-900/70 p-8 shadow-xl text-center space-y-4">
        <h1 className="text-3xl font-bold tracking-tight text-white">BhavDisha</h1>
        <p className="text-slate-400 text-sm">
          React + Tailwind CSS + Node.js starter
        </p>
        <div className="rounded-lg bg-slate-800/80 px-4 py-2 text-xs text-slate-300">
          API status: {health ?? 'Checking...'}
        </div>
      </div>
    </main>
  )
}

export default App
