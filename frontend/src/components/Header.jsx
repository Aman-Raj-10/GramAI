import { PhoneCall, ShieldCheck, Sprout, Languages, Radio } from 'lucide-react'
import { LANGUAGES, UI_TEXT } from '../lib/i18n'

function ModePill({ label, live }) {
  return (
    <span
      className={`inline-flex items-center gap-1.5 rounded-full px-2.5 py-0.5 text-xs font-medium border ${
        live
          ? 'bg-emerald-50 text-emerald-800 border-emerald-200'
          : 'bg-white text-slate-600 border-slate-200'
      }`}
    >
      <span
        className={`h-1.5 w-1.5 rounded-full ${live ? 'bg-emerald-500' : 'bg-amber-500'}`}
        aria-hidden="true"
      />
      {label}
    </span>
  )
}

export default function Header({ language, onLanguageChange, health, activeTab, onTabChange }) {
  const t = UI_TEXT[language] || UI_TEXT.en
  const geminiLive = health?.integrations?.gemini?.mode === 'LIVE_GEMINI'
  const bhashiniLive = health?.integrations?.bhashini_voice?.mode === 'LIVE_BHASHINI'
  const exotelLive = health?.integrations?.exotel_telephony?.mode === 'LIVE_EXOTEL'

  const tabs = [
    { id: 'call', label: t.tabs.call, icon: PhoneCall },
    { id: 'eligibility', label: t.tabs.eligibility, icon: ShieldCheck },
    { id: 'schemes', label: t.tabs.schemes, icon: Sprout },
    { id: 'integrations', label: t.tabs.integrations, icon: Radio },
  ]

  return (
    <header className="sticky top-0 z-30 border-b border-emerald-100 bg-white/95 backdrop-blur">
      <div className="mx-auto max-w-7xl px-4 sm:px-6 lg:px-8">
        <div className="flex flex-col gap-3 py-3 md:flex-row md:items-center md:justify-between">
          <div className="flex items-center gap-3">
            <div className="flex h-11 w-11 items-center justify-center rounded-2xl bg-emerald-700 text-white shadow-sm">
              <Sprout className="h-6 w-6" aria-hidden="true" />
            </div>
            <div>
              <div className="flex items-center gap-2">
                <h1 className="text-xl font-extrabold tracking-tight text-emerald-950">GramAI</h1>
                <span className="rounded-md bg-emerald-100 px-2 py-0.5 text-[11px] font-semibold text-emerald-800">
                  12 Verified Schemes
                </span>
              </div>
              <p className="text-xs text-slate-600">{t.brandTagline}</p>
            </div>
          </div>

          <div className="flex flex-wrap items-center gap-2">
            {health && (
              <div className="hidden lg:flex items-center gap-1.5 mr-2" aria-label="Integration modes">
                <ModePill label={geminiLive ? 'Gemini Live' : 'Local RAG Fallback'} live={geminiLive} />
                <ModePill label={bhashiniLive ? 'BHASHINI Live' : 'Browser Speech'} live={bhashiniLive} />
                <ModePill label={exotelLive ? 'Exotel Live' : 'Simulator Mode'} live={exotelLive} />
              </div>
            )}

            <div
              className="inline-flex items-center rounded-xl border border-emerald-200 bg-emerald-50/70 p-1"
              role="group"
              aria-label="Select language"
            >
              <Languages className="ml-1.5 mr-1 h-4 w-4 text-emerald-700" aria-hidden="true" />
              {LANGUAGES.map((lang) => (
                <button
                  key={lang.code}
                  type="button"
                  onClick={() => onLanguageChange(lang.code)}
                  className={`rounded-lg px-3 py-1 text-xs font-semibold transition ${
                    language === lang.code
                      ? 'bg-emerald-700 text-white shadow-sm'
                      : 'text-emerald-900 hover:bg-emerald-100'
                  }`}
                >
                  {lang.label}
                </button>
              ))}
            </div>
          </div>
        </div>

        <nav className="flex gap-1 overflow-x-auto pb-2" aria-label="Primary sections">
          {tabs.map((tab) => {
            const Icon = tab.icon
            const active = activeTab === tab.id
            return (
              <button
                key={tab.id}
                type="button"
                onClick={() => onTabChange(tab.id)}
                className={`inline-flex shrink-0 items-center gap-2 rounded-xl px-4 py-2 text-sm font-semibold transition ${
                  active
                    ? 'bg-emerald-700 text-white shadow-sm'
                    : 'text-emerald-900 hover:bg-emerald-50'
                }`}
                aria-current={active ? 'page' : undefined}
              >
                <Icon className="h-4 w-4" aria-hidden="true" />
                {tab.label}
              </button>
            )
          })}
        </nav>
      </div>
    </header>
  )
}
