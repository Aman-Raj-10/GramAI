import { useState } from 'react'
import { ChevronDown, ChevronRight, ShieldCheck } from 'lucide-react'
import { UI_TEXT } from '../lib/i18n'

function StatusDot({ state }) {
  const color =
    state === 'configured'
      ? 'bg-[#0D7055]'
      : state === 'fallback'
      ? 'bg-[#FFC857]'
      : 'bg-[#DC2626]'
  return <span className={`h-2 w-2 rounded-full ${color}`} aria-hidden="true" />
}

export default function IntegrationStatus({ health, language, backendError }) {
  const t = UI_TEXT[language] || UI_TEXT.en
  const s = t.statusPage
  const [devOpen, setDevOpen] = useState(false)

  const gemini = health?.integrations?.gemini
  const sarvam = health?.integrations?.sarvam_voice
  const exotel = health?.integrations?.exotel_telephony

  const geminiConfigured = Boolean(gemini?.configured)
  const sarvamConfigured = Boolean(sarvam?.configured)
  const exotelConfigured = Boolean(exotel?.configured)

  const cards = [
    {
      title: s.geminiTitle,
      state: !health ? 'unavailable' : geminiConfigured ? 'configured' : 'fallback',
      label: !health
        ? s.unavailableState
        : geminiConfigured
        ? s.activeState
        : s.fallbackState,
      desc: !health
        ? s.endpointMissing
        : geminiConfigured
        ? s.geminiConfiguredDesc
        : s.geminiFallbackDesc,
      meta: gemini?.model ? `Model: ${gemini.model}` : null,
    },
    {
      title: s.sarvamTitle,
      state: !health ? 'unavailable' : sarvamConfigured ? 'configured' : 'unavailable',
      label: !health
        ? s.unavailableState
        : sarvamConfigured
        ? s.activeState
        : s.unavailableState,
      desc: !health
        ? s.endpointMissing
        : sarvamConfigured
        ? s.sarvamConfiguredDesc
        : s.sarvamUnavailableDesc,
      meta: sarvamConfigured
        ? `${sarvam?.stt_model || ''} / ${sarvam?.tts_model || ''}`.trim()
        : null,
      footnote: s.browserVoiceNote,
    },
    {
      title: s.exotelTitle,
      state: !health ? 'unavailable' : exotelConfigured ? 'configured' : 'fallback',
      label: !health
        ? s.unavailableState
        : exotelConfigured
        ? s.activeState
        : s.fallbackState,
      desc: !health
        ? s.endpointMissing
        : exotelConfigured
        ? s.exotelConfiguredDesc
        : s.exotelSimDesc,
      meta: exotel?.exophone ? `${s.exophoneLabel}: ${exotel.exophone}` : null,
    },
  ]

  const techRows = [
    { label: 'Schemes loaded', value: health?.schemes_loaded ?? '—' },
    {
      label: 'Supported languages',
      value: health?.supported_languages?.join(', ') || 'hi, gu, en',
    },
    {
      label: 'Telephony sample rates',
      value: sarvam?.telephony_ready_rates?.map((r) => `${r} Hz`).join(' / ') || '8000 Hz / 16000 Hz',
    },
    { label: 'Web simulator voice', value: 'Browser Web Speech API (client-side)' },
    { label: 'Health endpoint', value: 'GET /api/health' },
  ]

  return (
    <div className="space-y-6">
      <div>
        <h1 className="text-2xl sm:text-[32px] font-extrabold tracking-tight text-[#111827]">
          {s.title}
        </h1>
        <p className="mt-1 text-sm sm:text-base text-[#4B5563]">{s.subtitle}</p>
      </div>

      {backendError && (
        <div className="rounded-2xl border border-[#FFC857] bg-white px-5 py-3.5 text-sm font-medium text-[#064E3B]">
          {s.backendUnreachable}
        </div>
      )}

      {/* Three integration cards: Gemini AI | Sarvam AI Voice | Exotel Telephony */}
      <div className="grid grid-cols-1 gap-4 md:grid-cols-3">
        {cards.map((c) => (
          <div
            key={c.title}
            className="rounded-2xl border border-black/8 bg-white p-6 flex flex-col justify-between gap-3"
          >
            <div>
              <div className="inline-flex items-center gap-2 text-xs font-bold text-[#064E3B]">
                <StatusDot state={c.state} />
                <span>{c.label}</span>
              </div>
              <h2 className="mt-2.5 text-lg font-extrabold text-[#111827]">{c.title}</h2>
              <p className="mt-1.5 text-sm text-[#4B5563] leading-relaxed">{c.desc}</p>
              {c.footnote && (
                <p className="mt-2.5 rounded-xl bg-[#F4F3EB] px-3 py-2 text-xs text-[#374151] leading-relaxed">
                  {c.footnote}
                </p>
              )}
            </div>
            {c.meta && (
              <p className="text-xs font-semibold text-[#0D7055] border-t border-black/6 pt-2.5">
                {c.meta}
              </p>
            )}
          </div>
        ))}
      </div>

      {/* Honest outbound call security policy (replaces public outbound call form) */}
      <div className="rounded-2xl border border-black/8 bg-white p-6 flex items-start gap-3.5">
        <div className="flex h-10 w-10 shrink-0 items-center justify-center rounded-xl bg-[#064E3B]/10 text-[#064E3B]">
          <ShieldCheck className="h-5 w-5" aria-hidden="true" />
        </div>
        <div>
          <h2 className="text-base font-extrabold text-[#111827]">{s.outboundPolicyTitle}</h2>
          <p className="mt-1 text-sm text-[#4B5563] leading-relaxed">{s.outboundPolicyDesc}</p>
        </div>
      </div>

      {/* Collapsible Developer Settings — non-sensitive technical info only */}
      <div className="rounded-2xl border border-black/8 bg-white overflow-hidden">
        <button
          type="button"
          onClick={() => setDevOpen((o) => !o)}
          aria-expanded={devOpen}
          className="flex w-full items-center gap-2 px-6 py-4 text-left text-sm font-extrabold text-[#111827] hover:bg-[#F4F3EB]/50 transition"
        >
          {devOpen ? (
            <ChevronDown className="h-4 w-4 text-[#064E3B]" aria-hidden="true" />
          ) : (
            <ChevronRight className="h-4 w-4 text-[#064E3B]" aria-hidden="true" />
          )}
          {s.devSettingsTitle}
        </button>

        {devOpen && (
          <div className="border-t border-black/6 px-6 py-4 divide-y divide-black/6 text-xs">
            {techRows.map((row) => (
              <div key={row.label} className="flex flex-col sm:flex-row sm:items-center sm:justify-between gap-1 py-2.5">
                <span className="font-semibold text-[#4B5563]">{row.label}</span>
                <code className="rounded bg-[#F4F3EB] px-2.5 py-1 font-mono text-[#064E3B]">
                  {row.value}
                </code>
              </div>
            ))}
          </div>
        )}
      </div>
    </div>
  )
}
