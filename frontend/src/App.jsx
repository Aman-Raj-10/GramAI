import { useEffect, useState } from 'react'
import Header from './components/Header'
import { HomeHero, HomeHowItWorks, HomeTryCallHeader } from './components/HomePage'
import CallSimulator from './components/CallSimulator'
import EligibilityWizard from './components/EligibilityWizard'
import SchemeExplorer from './components/SchemeExplorer'
import SchemeDetailModal from './components/SchemeDetailModal'
import IntegrationStatus from './components/IntegrationStatus'
import { api } from './lib/api'
import { HELPLINE_NUMBER, UI_TEXT } from './lib/i18n'

export default function App() {
  const [language, setLanguage] = useState('hi')
  const [activeTab, setActiveTab] = useState('home')
  const [health, setHealth] = useState(null)
  const [selectedSchemeId, setSelectedSchemeId] = useState(null)
  const [backendError, setBackendError] = useState('')

  const t = UI_TEXT[language] || UI_TEXT.en

  useEffect(() => {
    api
      .health()
      .then((data) => {
        setHealth(data)
        setBackendError('')
      })
      .catch(() => {
        setBackendError('status')
      })
  }, [])

  const handleSelectLanguageAndCall = (langCode) => {
    setLanguage(langCode)
    setActiveTab('call')
    window.scrollTo({ top: 0, behavior: 'smooth' })
  }

  const handleScrollToHow = () => {
    const el = document.getElementById('how-it-works')
    if (el) el.scrollIntoView({ behavior: 'smooth' })
  }

  const showSimulator = activeTab === 'home' || activeTab === 'call'
  const helplineNumber = health?.integrations?.exotel_telephony?.exophone || HELPLINE_NUMBER

  return (
    <div className="min-h-screen flex flex-col bg-[#F4F3EB] text-[#111827]">
      <Header
        language={language}
        onLanguageChange={setLanguage}
        activeTab={activeTab}
        onTabChange={(tab) => {
          setActiveTab(tab)
          window.scrollTo({ top: 0, behavior: 'smooth' })
        }}
      />

      <main className="mx-auto w-full max-w-6xl flex-1 px-4 py-6 sm:px-6 lg:px-8">
        {backendError && activeTab !== 'status' && (
          <div className="mb-5 rounded-2xl border border-[#FFC857] bg-white px-4 py-3 text-sm text-[#064E3B]">
            {t.statusPage.backendUnreachable}
          </div>
        )}

        {/* Home hero */}
        {activeTab === 'home' && (
          <>
            <HomeHero
              language={language}
              onSelectLanguageAndCall={handleSelectLanguageAndCall}
              onScrollToHow={handleScrollToHow}
              helplineNumber={helplineNumber}
            />
            <HomeTryCallHeader language={language} />
          </>
        )}

        {/* Call page title */}
        {activeTab === 'call' && (
          <div className="mb-5">
            <h1 className="text-2xl sm:text-[32px] font-extrabold tracking-tight text-[#111827]">
              {t.callPageTitle}
            </h1>
          </div>
        )}

        {/* Single persistent CallSimulator instance shared across Home and Call
            so switching tabs never creates duplicate sessions, mics, timers, or speech. */}
        <div className={showSimulator ? 'block' : 'hidden'}>
          <CallSimulator
            language={language}
            onLanguageChange={setLanguage}
            health={health}
            onOpenScheme={setSelectedSchemeId}
          />
        </div>

        {/* Home lower section */}
        {activeTab === 'home' && <HomeHowItWorks language={language} />}

        {/* Other pages */}
        {activeTab === 'eligibility' && (
          <EligibilityWizard language={language} onOpenScheme={setSelectedSchemeId} />
        )}
        {activeTab === 'schemes' && (
          <SchemeExplorer language={language} onOpenScheme={setSelectedSchemeId} />
        )}
        {activeTab === 'status' && (
          <IntegrationStatus health={health} language={language} backendError={Boolean(backendError)} />
        )}
      </main>

      <footer className="mt-12 bg-[#0B3D2E] text-white/85">
        <div className="mx-auto flex max-w-6xl flex-col gap-2 px-4 py-5 text-xs sm:flex-row sm:items-center sm:justify-between sm:px-6 lg:px-8">
          <div className="flex items-center gap-2">
            <img src="/gramai-logo.svg" alt="" className="h-5 w-5 rounded" aria-hidden="true" />
            <p>{t.footerText}</p>
          </div>
          <a
            href={`tel:${helplineNumber}`}
            className="shrink-0 font-bold text-[#FFC857] hover:underline"
          >
            {t.helpline}: {helplineNumber}
          </a>
        </div>
      </footer>

      <SchemeDetailModal
        schemeId={selectedSchemeId}
        language={language}
        onClose={() => setSelectedSchemeId(null)}
      />
    </div>
  )
}
