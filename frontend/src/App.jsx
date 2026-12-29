import { useEffect, useState } from 'react'
import Header from './components/Header'
import CallSimulator from './components/CallSimulator'
import EligibilityWizard from './components/EligibilityWizard'
import SchemeExplorer from './components/SchemeExplorer'
import SchemeDetailModal from './components/SchemeDetailModal'
import IntegrationStatus from './components/IntegrationStatus'
import { api } from './lib/api'

export default function App() {
  const [language, setLanguage] = useState('hi')
  const [activeTab, setActiveTab] = useState('call')
  const [health, setHealth] = useState(null)
  const [selectedSchemeId, setSelectedSchemeId] = useState(null)
  const [backendError, setBackendError] = useState('')

  useEffect(() => {
    api
      .health()
      .then((data) => {
        setHealth(data)
        setBackendError('')
      })
      .catch((err) => {
        setBackendError(`Backend API unreachable (${err.message}). Start FastAPI on port 8000.`)
      })
  }, [])

  return (
    <div className="min-h-screen bg-gradient-to-b from-emerald-50/40 via-white to-white text-slate-900">
      <Header
        language={language}
        onLanguageChange={setLanguage}
        health={health}
        activeTab={activeTab}
        onTabChange={setActiveTab}
      />

      <main className="mx-auto max-w-7xl px-4 py-6 sm:px-6 lg:px-8">
        {backendError && (
          <div className="mb-4 rounded-2xl border border-amber-200 bg-amber-50 px-4 py-3 text-sm text-amber-950">
            {backendError}
          </div>
        )}

        {activeTab === 'call' && (
          <CallSimulator
            language={language}
            onLanguageChange={setLanguage}
            health={health}
            onOpenScheme={setSelectedSchemeId}
          />
        )}
        {activeTab === 'eligibility' && (
          <EligibilityWizard language={language} onOpenScheme={setSelectedSchemeId} />
        )}
        {activeTab === 'schemes' && (
          <SchemeExplorer language={language} onOpenScheme={setSelectedSchemeId} />
        )}
        {activeTab === 'integrations' && (
          <IntegrationStatus health={health} language={language} />
        )}
      </main>

      <footer className="mt-12 border-t border-emerald-100 bg-white py-6 text-center text-xs text-slate-500">
        <p>
          <strong className="text-emerald-900">GramAI</strong> — Verified official `.gov.in` / `.nic.in` scheme data
          only. API keys stored strictly in environment variables. Simulated or fallback modes are always labelled.
        </p>
      </footer>

      <SchemeDetailModal
        schemeId={selectedSchemeId}
        language={language}
        onClose={() => setSelectedSchemeId(null)}
      />
    </div>
  )
}
