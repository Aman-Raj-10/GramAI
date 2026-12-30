import { useEffect, useState } from 'react'
import { ExternalLink, Phone, Loader2 } from 'lucide-react'
import { api } from '../lib/api'
import { UI_TEXT } from '../lib/i18n'

export default function SchemeExplorer({ language, onOpenScheme }) {
  const t = UI_TEXT[language] || UI_TEXT.en
  const [schemes, setSchemes] = useState([])
  const [categories, setCategories] = useState([])
  const [activeCategory, setActiveCategory] = useState('')
  const [query, setQuery] = useState('')
  const [searchScores, setSearchScores] = useState(null)
  const [loading, setLoading] = useState(true)

  useEffect(() => {
    let cancelled = false
    setLoading(true)
    api
      .listSchemes(language, activeCategory)
      .then((res) => {
        if (cancelled) return
        setSchemes(res.schemes || [])
        if (res.categories?.length) setCategories(res.categories)
      })
      .finally(() => {
        if (!cancelled) setLoading(false)
      })
    return () => {
      cancelled = true
    }
  }, [language, activeCategory])

  const handleSearch = async (e) => {
    e.preventDefault()
    if (!query.trim()) {
      setSearchScores(null)
      return
    }
    setLoading(true)
    try {
      const hits = await api.searchSchemes(query.trim(), language, 12, activeCategory || null)
      const map = {}
      hits.forEach((h) => {
        map[h.scheme_id] = h
      })
      setSearchScores(map)
    } finally {
      setLoading(false)
    }
  }

  const displayed = searchScores
    ? schemes
        .filter((s) => searchScores[s.id])
        .sort((a, b) => searchScores[b.id].score - searchScores[a.id].score)
    : schemes

  return (
    <div className="space-y-6">
      <h1 className="text-2xl sm:text-[32px] font-extrabold tracking-tight text-[#111827]">
        {t.schemesTitle}
      </h1>

      {/* Search bar + golden Search button + Category dropdown */}
      <form
        onSubmit={handleSearch}
        className="flex flex-col gap-2.5 sm:flex-row sm:items-center"
      >
        <input
          type="search"
          value={query}
          onChange={(e) => {
            setQuery(e.target.value)
            if (!e.target.value.trim()) setSearchScores(null)
          }}
          placeholder={t.searchPlaceholder}
          className="flex-1 rounded-full border border-black/15 bg-white px-5 py-3 text-sm text-[#111827] placeholder:text-gray-400 focus:border-[#0D7055] focus:outline-none"
        />
        <div className="flex items-center gap-2.5">
          <button
            type="submit"
            className="shrink-0 rounded-full bg-[#FFC857] px-6 py-3 text-sm font-extrabold text-[#064E3B] hover:brightness-95 transition"
          >
            {t.searchBtn}
          </button>
          <select
            value={activeCategory}
            onChange={(e) => setActiveCategory(e.target.value)}
            aria-label={t.allCategories}
            className="flex-1 sm:flex-initial rounded-full border border-black/15 bg-white px-4 py-3 text-sm font-medium text-[#1F2937] focus:border-[#0D7055] focus:outline-none"
          >
            <option value="">{t.allCategories}</option>
            {categories.map((cat) => (
              <option key={cat} value={cat}>
                {cat}
              </option>
            ))}
          </select>
        </div>
      </form>

      {loading ? (
        <div className="flex items-center justify-center py-14 text-[#064E3B] text-sm font-semibold">
          <Loader2 className="h-5 w-5 animate-spin mr-2" />
          {t.loadingSchemes}
        </div>
      ) : displayed.length === 0 ? (
        <div className="rounded-2xl border border-black/8 bg-white p-10 text-center text-sm text-[#4B5563]">
          {t.noSchemesFound}
        </div>
      ) : (
        <div className="grid grid-cols-1 gap-4 md:grid-cols-2 lg:grid-cols-3">
          {displayed.map((s) => {
            const hit = searchScores?.[s.id]
            return (
              <article
                key={s.id}
                className="flex flex-col justify-between rounded-2xl border border-black/8 bg-white p-5 hover:border-[#0D7055]/40 transition"
              >
                <div>
                  <div className="flex items-center justify-between gap-2 mb-3">
                    <span className="rounded-full bg-[#F4F3EB] px-3 py-1 text-[11px] font-bold text-[#064E3B]">
                      {s.category}
                    </span>
                    {hit && (
                      <span className="rounded-full bg-[#FFC857] px-2.5 py-0.5 text-[11px] font-extrabold text-[#064E3B]">
                        {(hit.score * 100).toFixed(0)}%
                      </span>
                    )}
                  </div>
                  <h2 className="text-base font-extrabold text-[#111827] leading-snug">
                    {s.name}
                  </h2>
                  <p className="mt-2 text-sm text-[#4B5563] line-clamp-3 leading-relaxed">
                    {s.summary}
                  </p>
                </div>

                <div className="mt-5 space-y-2.5">
                  {s.source?.helplines?.length > 0 && (
                    <div className="inline-flex items-center gap-1.5 text-xs font-bold text-[#111827]">
                      <Phone className="h-3.5 w-3.5 text-[#0D7055]" aria-hidden="true" />
                      {t.helpline}: {s.source.helplines[0]}
                    </div>
                  )}
                  <button
                    type="button"
                    onClick={() => onOpenScheme(s.id)}
                    className="w-full rounded-full bg-[#064E3B] px-4 py-2.5 text-xs font-bold text-white hover:bg-[#0D7055] transition"
                  >
                    {t.viewDetails}
                  </button>
                  {s.source?.portal_url && (
                    <div className="text-center">
                      <a
                        href={s.source.portal_url}
                        target="_blank"
                        rel="noreferrer"
                        className="inline-flex items-center gap-1 text-xs font-semibold text-[#0D7055] hover:underline"
                      >
                        {s.source.portal_url.replace('https://', '')}
                        <ExternalLink className="h-3 w-3" />
                      </a>
                    </div>
                  )}
                </div>
              </article>
            )
          })}
        </div>
      )}
    </div>
  )
}
