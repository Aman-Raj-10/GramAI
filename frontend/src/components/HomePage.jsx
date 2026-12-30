import { Phone } from 'lucide-react'
import { HELPLINE_NUMBER, UI_TEXT } from '../lib/i18n'

export function HomeHero({ language, onSelectLanguageAndCall, onScrollToHow, helplineNumber }) {
  const t = UI_TEXT[language] || UI_TEXT.en
  const activeHelpline = helplineNumber || HELPLINE_NUMBER

  const pressOptions = [
    { digit: '1', lang: 'hi', label: t.home.press1 },
    { digit: '2', lang: 'gu', label: t.home.press2 },
    { digit: '3', lang: 'en', label: t.home.press3 },
  ]

  return (
    <section className="pt-4 pb-10 sm:pt-8 sm:pb-12">
      <div className="grid grid-cols-1 items-center gap-8 lg:grid-cols-12 lg:gap-10">
        {/* Left column */}
        <div className="lg:col-span-7 space-y-5">
          <p className="text-xs sm:text-sm font-bold text-[#0D7055]">
            {t.home.eyebrow}
          </p>
          <h1 className="text-4xl sm:text-5xl lg:text-[56px] font-extrabold tracking-tight text-[#111827] leading-[1.08]">
            {t.home.heroTitle}
          </h1>
          <p className="max-w-xl text-base sm:text-lg text-[#4B5563] leading-relaxed">
            {t.home.heroSubtitle}
          </p>
          <div className="flex flex-wrap items-center gap-3 pt-1">
            <button
              type="button"
              onClick={() => onSelectLanguageAndCall(language)}
              className="rounded-full bg-[#FFC857] px-6 py-3 text-sm font-bold text-[#064E3B] hover:brightness-95 transition"
            >
              {t.home.tryDemoBtn}
            </button>
            <button
              type="button"
              onClick={onScrollToHow}
              className="rounded-full border border-[#064E3B] bg-white px-6 py-3 text-sm font-bold text-[#064E3B] hover:bg-[#064E3B]/5 transition"
            >
              {t.home.howItWorksBtn}
            </button>
          </div>
        </div>

        {/* Right column: Dark forest-green card */}
        <div className="lg:col-span-5">
          <div className="rounded-[24px] bg-[#0B3D2E] p-6 sm:p-8 text-white">
            <p className="text-2xl sm:text-[26px] font-extrabold leading-tight text-[#FFC857]">
              {t.home.cardTaglineLine1}
              <br />
              {t.home.cardTaglineLine2}
            </p>

            <div className="mt-6 space-y-2.5">
              {pressOptions.map((opt) => (
                <button
                  key={opt.digit}
                  type="button"
                  onClick={() => onSelectLanguageAndCall(opt.lang)}
                  className="flex w-full items-center justify-between rounded-xl bg-white/10 px-4 py-3 text-left text-sm font-semibold text-white hover:bg-white/20 transition"
                >
                  <span>{opt.label}</span>
                  <span className="text-xs font-bold text-[#FFC857]">→</span>
                </button>
              ))}
            </div>

            <div className="mt-6 border-t border-white/15 pt-4">
              <p className="text-xs font-medium text-white/75">{t.home.helplineLabel}</p>
              <a
                href={`tel:${activeHelpline}`}
                className="mt-1 inline-flex items-center gap-2 text-lg font-extrabold tracking-wide text-[#FFC857] hover:underline"
              >
                <Phone className="h-4 w-4 shrink-0" aria-hidden="true" />
                {activeHelpline}
              </a>
              <p className="mt-0.5 text-[11px] text-white/65">{t.home.callNowHint}</p>
            </div>
          </div>
        </div>
      </div>
    </section>
  )
}

export function HomeTryCallHeader({ language }) {
  const t = UI_TEXT[language] || UI_TEXT.en
  const steps = t.home.stepsBar || []

  return (
    <div className="mb-5 space-y-4">
      <h2 className="text-2xl sm:text-[28px] font-extrabold tracking-tight text-[#111827]">
        {t.home.tryCallHeading}
      </h2>
      <div className="grid grid-cols-2 gap-2.5 sm:grid-cols-4">
        {steps.map((label, idx) => (
          <div
            key={label}
            className={`rounded-xl px-4 py-2.5 text-xs sm:text-sm font-bold border ${
              idx === 0
                ? 'bg-[#064E3B]/10 text-[#064E3B] border-[#064E3B]/15'
                : idx === 1
                ? 'bg-[#FFC857] text-[#064E3B] border-[#FFC857]'
                : 'bg-white text-[#4B5563] border-black/10'
            }`}
          >
            {label}
          </div>
        ))}
      </div>
    </div>
  )
}

export function HomeHowItWorks({ language }) {
  const t = UI_TEXT[language] || UI_TEXT.en

  return (
    <section id="how-it-works" className="pt-12 pb-6 scroll-mt-24">
      <h2 className="text-2xl sm:text-[28px] font-extrabold tracking-tight text-[#111827] mb-5">
        {t.home.howItWorksTitle}
      </h2>
      <div className="grid grid-cols-1 gap-4 md:grid-cols-3">
        {t.home.howSteps.map((step) => (
          <div
            key={step.num}
            className="rounded-2xl border border-black/8 bg-white p-6"
          >
            <h3 className="text-lg font-extrabold text-[#064E3B]">{step.num}</h3>
            <p className="mt-2 text-sm text-[#4B5563] leading-relaxed">{step.desc}</p>
          </div>
        ))}
      </div>
    </section>
  )
}
