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
      className="fixed inset-0 z-50 flex items-center justify-center bg-emerald-950/50 p-4 backdrop-blur-sm"
      role="dialog"
      aria-modal="true"
      aria-label={scheme?.name || 'Scheme details'}
      onClick={onClose}
    >
      <div
        className="thin-scroll max-h-[90vh] w-full max-w-2xl overflow-y-auto rounded-3xl border border-emerald-200 bg-white p-6 shadow-2xl"
        onClick={(e) => e.stopPropagation()}
      >
        <div className="flex items-start justify-between gap-4 border-b border-emerald-100 pb-4">
          <div>
            {scheme && (
              <span className="rounded-md bg-emerald-100 px-2 py-0.5 text-[11px] font-bold text-emerald-800">
                {scheme.category} · Verified Official Source
              </span>
            )}
            <h2 className="mt-1.5 text-xl font-extrabold text-emerald-950">
              {loading ? 'Loading...' : scheme?.name}
            </h2>
          </div>
          <button
            type="button"
            onClick={onClose}
            className="rounded-xl p-2 text-slate-500 hover:bg-emerald-50 hover:text-emerald-900"
            aria-label="Close modal"
          >
            <X className="h-5 w-5" />
          </button>
        </div>

        {loading || !scheme ? (
          <div className="flex items-center justify-center py-12 text-emerald-800">
            <Loader2 className="h-5 w-5 animate-spin mr-2" /> Fetching verified record...
          </div>
        ) : (
          <div className="mt-5 space-y-5 text-sm">
            <p className="text-slate-700 leading-relaxed">{scheme.summary}</p>

            <section>
              <h3 className="font-bold text-emerald-950 mb-2">{t.benefits}</h3>
              <ul className="space-y-1.5 list-disc pl-5 text-slate-700">
                {scheme.benefits.map((b, i) => (
                  <li key={i}>{b}</li>
                ))}
              </ul>
            </section>

            <section className="rounded-2xl border border-emerald-200 bg-emerald-50/50 p-4">
              <h3 className="font-bold text-emerald-950 mb-2">{t.documentsChecklist}</h3>
              <div className="space-y-2">
                {scheme.documents.map((doc, i) => {
                  const done = !!checkedDocs[i]
                  return (
                    <button
                      key={i}
                      type="button"
                      onClick={() => setCheckedDocs((c) => ({ ...c, [i]: !c[i] }))}
                      className="flex w-full items-start gap-2.5 text-left rounded-xl bg-white border border-emerald-100 px-3 py-2 hover:bg-emerald-50 transition"
                    >
                      {done ? (
                        <CheckSquare className="h-4 w-4 shrink-0 mt-0.5 text-emerald-700" />
                      ) : (
                        <Square className="h-4 w-4 shrink-0 mt-0.5 text-slate-400" />
                      )}
                      <span className={done ? 'line-through text-slate-400' : 'text-slate-800'}>{doc}</span>
                    </button>
                  )
                })}
              </div>
            </section>

            <section>
              <h3 className="inline-flex items-center gap-1.5 font-bold text-emerald-950 mb-2">
                <ListOrdered className="h-4 w-4 text-emerald-700" />
                {t.applicationSteps}
              </h3>
              <ol className="space-y-2 list-decimal pl-5 text-slate-700">
                {scheme.application_steps.map((st, i) => (
                  <li key={i}>{st}</li>
                ))}
              </ol>
            </section>

            {scheme.exclusions?.length > 0 && (
              <section className="rounded-2xl border border-amber-200 bg-amber-50/60 p-4">
                <h3 className="inline-flex items-center gap-1.5 font-bold text-amber-900 mb-1.5">
                  <ShieldAlert className="h-4 w-4" />
                  {t.exclusions}
                </h3>
                <ul className="space-y-1 list-disc pl-5 text-xs text-amber-950">
                  {scheme.exclusions.map((ex, i) => (
                    <li key={i}>{ex}</li>
                  ))}
                </ul>
              </section>
            )}

            <section className="rounded-2xl bg-emerald-900 text-white p-4 flex flex-col gap-3 sm:flex-row sm:items-center sm:justify-between">
              <div>
                <p className="text-xs text-emerald-200 font-semibold">{scheme.source.portal_name}</p>
                <p className="text-[11px] text-emerald-100/80 mt-0.5">
                  Verified: {scheme.source.verified_date}
                  {scheme.source.support_note ? ` · ${scheme.source.support_note}` : ''}
                </p>
                {scheme.source.helplines?.length > 0 && (
                  <p className="mt-1 inline-flex items-center gap-1.5 text-xs font-bold text-white">
                    <Phone className="h-3.5 w-3.5" />
                    {t.helpline}: {scheme.source.helplines.join(' / ')}
                  </p>
                )}
              </div>
              <a
                href={scheme.source.portal_url}
                target="_blank"
                rel="noreferrer"
                className="inline-flex shrink-0 items-center gap-1.5 rounded-xl bg-white px-4 py-2 text-xs font-bold text-emerald-900 hover:bg-emerald-50"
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
