import { LANGUAGES, UI_TEXT } from '../lib/i18n'

export default function Header({ language, onLanguageChange, activeTab, onTabChange }) {
  const t = UI_TEXT[language] || UI_TEXT.en

  const tabs = [
    { id: 'home', label: t.tabs.home },
    { id: 'call', label: t.tabs.call },
    { id: 'eligibility', label: t.tabs.eligibility },
    { id: 'schemes', label: t.tabs.schemes },
    { id: 'status', label: t.tabs.status },
  ]

  return (
    <header className="sticky top-0 z-30 border-b border-black/8 bg-white">
      <div className="mx-auto max-w-6xl px-4 sm:px-6 lg:px-8">
        {/* Top row: Brand left | Center nav (desktop) | Golden language switcher right (always visible) */}
        <div className="flex min-h-[68px] flex-wrap items-center justify-between gap-2 py-2.5 md:flex-nowrap md:gap-4">
          {/* Left: Refined SVG logo + GramAI wordmark */}
          <button
            type="button"
            onClick={() => onTabChange('home')}
            className="inline-flex shrink-0 items-center gap-2.5 rounded-xl focus-visible:outline-offset-4"
            aria-label="GramAI Home"
          >
            <img
              src="/gramai-logo.svg"
              alt="GramAI"
              className="h-9 w-9 sm:h-10 sm:w-10 rounded-[10px] shrink-0"
              width="40"
              height="40"
            />
            <span className="text-[20px] sm:text-[22px] font-extrabold tracking-tight leading-none">
              <span className="text-[#064E3B]">Gram</span>
              <span className="text-[#0D7055]">AI</span>
            </span>
          </button>

          {/* Center: Desktop navigation */}
          <nav
            className="hidden md:flex items-center gap-1"
            aria-label="Primary navigation"
          >
            {tabs.map((tab) => {
              const active = activeTab === tab.id
              return (
                <button
                  key={tab.id}
                  type="button"
                  onClick={() => onTabChange(tab.id)}
                  aria-current={active ? 'page' : undefined}
                  className={`rounded-full px-4 py-2 text-sm font-semibold transition whitespace-nowrap ${
                    active
                      ? 'bg-[#064E3B] text-white'
                      : 'text-[#1F2937] hover:bg-[#F4F3EB] hover:text-[#064E3B]'
                  }`}
                >
                  {tab.label}
                </button>
              )
            })}
          </nav>

          {/* Right: Always-visible golden-yellow language pill switcher (desktop + mobile) */}
          <div
            className="inline-flex shrink-0 items-center rounded-full bg-[#FFC857] p-1 gap-0.5"
            role="group"
            aria-label="Select language"
          >
            {LANGUAGES.map((lang) => {
              const active = language === lang.code
              return (
                <button
                  key={lang.code}
                  type="button"
                  onClick={() => onLanguageChange(lang.code)}
                  aria-pressed={active}
                  className={`rounded-full px-2 sm:px-2.5 py-1 text-[11px] sm:text-xs font-bold leading-tight transition whitespace-nowrap ${
                    active
                      ? 'bg-[#064E3B] text-white'
                      : 'text-[#064E3B] hover:bg-[#064E3B]/10'
                  }`}
                >
                  {lang.label}
                </button>
              )
            })}
          </div>
        </div>

        {/* Mobile navigation row */}
        <nav
          className="flex md:hidden items-center gap-1 overflow-x-auto pb-2.5 pt-0.5 -mx-1 px-1"
          aria-label="Mobile navigation"
        >
          {tabs.map((tab) => {
            const active = activeTab === tab.id
            return (
              <button
                key={tab.id}
                type="button"
                onClick={() => onTabChange(tab.id)}
                aria-current={active ? 'page' : undefined}
                className={`shrink-0 rounded-full px-3.5 py-1.5 text-xs font-semibold transition whitespace-nowrap ${
                  active
                    ? 'bg-[#064E3B] text-white'
                    : 'text-[#1F2937] bg-[#F4F3EB]/70 hover:bg-[#F4F3EB]'
                }`}
              >
                {tab.label}
              </button>
            )
          })}
        </nav>
      </div>
    </header>
  )
}
