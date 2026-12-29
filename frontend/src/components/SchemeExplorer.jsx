import { useEffect, useState } from 'react'
import { Search, ExternalLink, Phone, FileText, Loader2 } from 'lucide-react'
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
    <div className="space-y-5">
      <div className="rounded-3xl border border-emerald-200 bg-white p-5 shadow-sm space-y-4">
        <form onSubmit={handleSearch} className="flex flex-col gap-2 sm:flex-row">
          <div className="relative flex-1">
            <Search className="absolute left-3.5 top-1/2 -translate-y-1/2 h-4 w-4 text-emerald-700" />
            <input
              type="search"
              value={query}
              onChange={(e) => {
                setQuery(e.target.value)
                if (!e.target.value.trim()) setSearchScores(null)
              }}
              placeholder={t.searchPlaceholder}
              className="w-full rounded-xl border border-emerald-200 bg-white pl-10 pr-4 py-2.5 text-sm focus:border-emerald-600 focus:outline-none"
            />
          </div>
          <button
            type="submit"
            className="rounded-xl bg-emerald-700 px-5 py-2.5 text-sm font-bold text-white hover:bg-emerald-800 transition"
          >
            RAG Search
          </button>
        </form>

        <div className="flex flex-wrap gap-1.5">
          <button
            type="button"
            onClick={() => setActiveCategory('')}
            className={`rounded-full px-3 py-1 text-xs font-semibold transition border ${
              activeCategory === ''
                ? 'bg-emerald-700 text-white border-emerald-700'
                : 'bg-emerald-50 text-emerald-900 border-emerald-200 hover:bg-emerald-100'
            }`}
          >
            {t.allCategories}
          </button>
          {categories.map((cat) => (
            <button
              key={cat}
              type="button"
              onClick={() => setActiveCategory(cat)}
              className={`rounded-full px-3 py-1 text-xs font-semibold transition border ${
                activeCategory === cat
                  ? 'bg-emerald-700 text-white border-emerald-700'
                  : 'bg-white text-emerald-900 border-emerald-200 hover:bg-emerald-50'
              }`}
            >
              {cat}
            </button>
          ))}
        </div>
      </div>

      {loading ? (
        <div className="flex items-center justify-center py-12 text-emerald-800">
          <Loader2 className="h-5 w-5 animate-spin mr-2" /> Loading verified schemes...
        </div>
      ) : (
        <div className="grid grid-cols-1 gap-4 md:grid-cols-2 lg:grid-cols-3">
          {displayed.map((s) => {
            const hit = searchScores?.[s.id]
            return (
              <article
                key={s.id}
                className="flex flex-col justify-between rounded-2xl border border-emerald-100 bg-white p-5 shadow-sm hover:border-emerald-300 transition"
              >
                <div>
                  <div className="flex items-center justify-between gap-2 mb-2">
                    <span className="rounded-md bg-emerald-50 px-2 py-0.5 text-[11px] font-semibold text-emerald-800 border border-emerald-200">
                      {s.category}
                    </span>
                    {hit && (
                      <span className="rounded-md bg-emerald-700 px-2 py-0.5 text-[11px] font-bold text-white">
                        Score {(hit.score * 100).toFixed(0)}%
                      </span>
                    )}
                  </div>
                  <h3 className="text-base font-bold text-emerald-950">{s.name}</h3>
                  <p className="mt-1.5 text-sm text-slate-600 line-clamp-3">{s.summary}</p>
                </div>

                <div className="mt-4 space-y-3 border-t border-emerald-100 pt-3">
                  {s.source?.helplines?.length > 0 && (
                    <div className="inline-flex items-center gap-1.5 text-xs font-semibold text-emerald-900">
                      <Phone className="h-3.5 w-3.5 text-emerald-700" />
                      {t.helpline}: {s.source.helplines[0]}
                    </div>
                  )}
                  <div className="flex items-center justify-between gap-2">
                    <button
                      type="button"
                      onClick={() => onOpenScheme(s.id)}
                      className="inline-flex items-center gap-1.5 rounded-xl bg-emerald-700 px-3.5 py-1.5 text-xs font-bold text-white hover:bg-emerald-800 transition"
                    >
                      <FileText className="h-3.5 w-3.5" />
                      {t.viewDetails}
                    </button>
                    <a
                      href={s.source?.portal_url}
                      target="_blank"
                      rel="noreferrer"
                      className="inline-flex items-center gap-1 text-xs font-semibold text-emerald-800 hover:underline"
                    >
                      {s.source?.portal_url?.replace('https://', '')}
                      <ExternalLink className="h-3 w-3" />
                    </a>
                  </div>
                </div>
              </article>
            )
          })}
        </div>
      )}
    </div>
  )
}
