import { useEffect, useState } from 'react'
import { X, ExternalLink, Phone, CheckSquare, Square, ListOrdered, ShieldAlert, Loader2 } from 'lucide-react'
import { api } from '../lib/api'
import { UI_TEXT } from '../lib/i18n'

export default function SchemeDetailModal({ schemeId, language, onClose }) {
  const t = UI_TEXT[language] || UI_TEXT.en
  const [scheme, setScheme] = useState(null)
  const [checkedDocs, setCheckedDocs] = useState({})
  const [loading, setLoading] = useState(true)

  useEffect(() => {
    if (!schemeId) return
    setLoading(true)
    setCheckedDocs({})
    api
      .getScheme(schemeId, language)
      .then(setScheme)
      .finally(() => setLoading(false))
  }, [schemeId, language])

  useEffect(() => {
    const onKey = (e) => {
      if (e.key === 'Escape') onClose()
    }
    window.addEventListener('keydown', onKey)
    return () => window.removeEventListener('keydown', onKey)
  }, [onClose])

  if (!schemeId) return null

  return (
    <div
      className="fixed inset-0 z-50 flex items-center justify-center bg-[#064E3B]/50 p-4 backdrop-blur-xs"
      role="dialog"
      aria-modal="true"
      aria-label={scheme?.name || 'Scheme details'}
      onClick={onClose}
    >
      <div
        className="thin-scroll max-h-[90vh] w-full max-w-2xl overflow-y-auto rounded-[24px] border border-black/10 bg-white p-6"
        onClick={(e) => e.stopPropagation()}
      >
        <div className="flex items-start justify-between gap-4 border-b border-black/8 pb-4">
          <div>
            {scheme && (
              <span className="inline-block rounded-full bg-[#F4F3EB] px-3 py-0.5 text-[11px] font-bold text-[#064E3B]">
                {scheme.category}
              </span>
            )}
            <h2 className="mt-2 text-xl font-extrabold text-[#111827]">
              {loading ? '...' : scheme?.name}
            </h2>
          </div>
          <button
            type="button"
            onClick={onClose}
            className="rounded-full p-2 text-[#4B5563] hover:bg-[#F4F3EB] hover:text-[#064E3B]"
            aria-label="Close modal"
          >
            <X className="h-5 w-5" />
          </button>
        </div>

        {loading || !scheme ? (
          <div className="flex items-center justify-center py-12 text-[#064E3B] text-sm font-semibold">
            <Loader2 className="h-5 w-5 animate-spin mr-2" />
            {t.loadingSchemes}
          </div>
        ) : (
          <div className="mt-5 space-y-5 text-sm">
            <p className="text-[#374151] leading-relaxed">{scheme.summary}</p>

            <section>
              <h3 className="font-extrabold text-[#111827] mb-2">{t.benefits}</h3>
              <ul className="space-y-1.5 list-disc pl-5 text-[#374151]">
                {scheme.benefits.map((b, i) => (
                  <li key={i}>{b}</li>
                ))}
              </ul>
            </section>

            <section className="rounded-2xl bg-[#F4F3EB] p-4">
              <h3 className="font-extrabold text-[#064E3B] mb-2.5">{t.documentsChecklist}</h3>
              <div className="space-y-2">
                {scheme.documents.map((doc, i) => {
                  const done = !!checkedDocs[i]
                  return (
                    <button
                      key={i}
                      type="button"
                      onClick={() => setCheckedDocs((c) => ({ ...c, [i]: !c[i] }))}
                      className="flex w-full items-start gap-2.5 text-left rounded-xl bg-white border border-black/8 px-3.5 py-2.5 hover:border-[#0D7055]/40 transition"
                    >
                      {done ? (
                        <CheckSquare className="h-4 w-4 shrink-0 mt-0.5 text-[#0D7055]" />
                      ) : (
                        <Square className="h-4 w-4 shrink-0 mt-0.5 text-gray-400" />
                      )}
                      <span className={done ? 'line-through text-gray-400' : 'text-[#1F2937]'}>
                        {doc}
                      </span>
                    </button>
                  )
                })}
              </div>
            </section>

            <section>
              <h3 className="inline-flex items-center gap-1.5 font-extrabold text-[#111827] mb-2">
                <ListOrdered className="h-4 w-4 text-[#0D7055]" />
                {t.applicationSteps}
              </h3>
              <ol className="space-y-2 list-decimal pl-5 text-[#374151]">
                {scheme.application_steps.map((st, i) => (
                  <li key={i}>{st}</li>
                ))}
              </ol>
            </section>

            {scheme.exclusions?.length > 0 && (
              <section className="rounded-2xl border border-[#FFC857] bg-[#FFC857]/15 p-4">
                <h3 className="inline-flex items-center gap-1.5 font-extrabold text-[#064E3B] mb-1.5">
                  <ShieldAlert className="h-4 w-4" />
                  {t.exclusions}
                </h3>
                <ul className="space-y-1 list-disc pl-5 text-xs text-[#1F2937]">
                  {scheme.exclusions.map((ex, i) => (
                    <li key={i}>{ex}</li>
                  ))}
                </ul>
              </section>
            )}

            <section className="rounded-2xl bg-[#0B3D2E] text-white p-4 flex flex-col gap-3 sm:flex-row sm:items-center sm:justify-between">
              <div>
                <p className="text-xs text-[#FFC857] font-bold">{scheme.source.portal_name}</p>
                <p className="text-[11px] text-white/75 mt-0.5">
                  {scheme.source.verified_date}
                  {scheme.source.support_note ? ` · ${scheme.source.support_note}` : ''}
                </p>
                {scheme.source.helplines?.length > 0 && (
                  <p className="mt-1 inline-flex items-center gap-1.5 text-xs font-bold text-white">
                    <Phone className="h-3.5 w-3.5 text-[#FFC857]" />
                    {t.helpline}: {scheme.source.helplines.join(' / ')}
                  </p>
                )}
              </div>
              <a
                href={scheme.source.portal_url}
                target="_blank"
                rel="noreferrer"
                className="inline-flex shrink-0 items-center justify-center gap-1.5 rounded-full bg-[#FFC857] px-5 py-2.5 text-xs font-extrabold text-[#064E3B] hover:brightness-95 transition"
              >
                {t.officialPortal}
                <ExternalLink className="h-3.5 w-3.5" />
              </a>
            </section>
          </div>
        )}
      </div>
    </div>
  )
}
