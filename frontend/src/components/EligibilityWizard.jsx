import { useState } from 'react'
import { ShieldCheck, CheckCircle2, XCircle, HelpCircle, ExternalLink, Loader2 } from 'lucide-react'
import { api } from '../lib/api'
import { UI_TEXT } from '../lib/i18n'

const EMPTY_PROFILE = {
  state: 'Gujarat',
  is_rural: true,
  age: 35,
  gender: 'male',
  is_farmer: true,
  owns_land: true,
  land_hectares: 1.5,
  is_income_tax_payer: false,
  is_govt_employee: false,
  is_existing_lpg_household: true,
  is_kutcha_or_houseless: false,
  is_bpl_or_secc_deprived: false,
  willing_manual_work: false,
  covered_by_nps_esic_epfo: false,
  has_water_source: true,
}

const STATES = ['Gujarat', 'Maharashtra', 'Uttar Pradesh', 'Rajasthan', 'Madhya Pradesh', 'Other State']

function ToggleField({ label, checked, onChange }) {
  return (
    <label className="flex items-center justify-between gap-3 rounded-xl border border-emerald-100 bg-white px-3.5 py-2.5 text-sm cursor-pointer hover:bg-emerald-50/50 transition">
      <span className="font-medium text-slate-800">{label}</span>
      <input
        type="checkbox"
        checked={Boolean(checked)}
        onChange={(e) => onChange(e.target.checked)}
        className="h-4 w-4 accent-emerald-700 rounded"
      />
    </label>
  )
}

export default function EligibilityWizard({ language, onOpenScheme }) {
  const t = UI_TEXT[language] || UI_TEXT.en
  const [profile, setProfile] = useState(EMPTY_PROFILE)
  const [results, setResults] = useState(null)
  const [loading, setLoading] = useState(false)
  const [error, setError] = useState('')

  const update = (key, val) => setProfile((p) => ({ ...p, [key]: val }))

  const runCheck = async (e) => {
    e.preventDefault()
    setLoading(true)
    setError('')
    try {
      const data = await api.screenEligibility(
        { ...profile, age: profile.age === '' ? null : Number(profile.age), land_hectares: profile.land_hectares === '' ? null : Number(profile.land_hectares) },
        language
      )
      setResults(data)
    } catch (err) {
      setError(err.message)
    } finally {
      setLoading(false)
    }
  }

  const badgeStyle = (status) => {
    if (status === 'eligible') return 'bg-emerald-100 text-emerald-900 border-emerald-200'
    if (status === 'likely_eligible') return 'bg-amber-50 text-amber-900 border-amber-200'
    if (status === 'not_eligible') return 'bg-red-50 text-red-800 border-red-200'
    return 'bg-slate-100 text-slate-700 border-slate-200'
  }

  return (
    <div className="space-y-6">
      <div className="rounded-3xl border border-emerald-200 bg-white p-6 shadow-sm">
        <div className="flex items-start gap-3 mb-5">
          <div className="flex h-10 w-10 items-center justify-center rounded-xl bg-emerald-100 text-emerald-800">
            <ShieldCheck className="h-5 w-5" />
          </div>
          <div>
            <h2 className="text-lg font-bold text-emerald-950">{t.eligibilityTitle}</h2>
            <p className="text-sm text-slate-600">{t.eligibilityDesc}</p>
          </div>
        </div>

        <form onSubmit={runCheck} className="space-y-5">
          <div className="grid grid-cols-1 gap-4 sm:grid-cols-2 lg:grid-cols-4">
            <label className="block text-sm">
              <span className="font-semibold text-emerald-950">State</span>
              <select
                value={profile.state}
                onChange={(e) => update('state', e.target.value)}
                className="mt-1 w-full rounded-xl border border-emerald-200 bg-white px-3 py-2 text-sm"
              >
                {STATES.map((st) => (
                  <option key={st} value={st}>
                    {st}
                  </option>
                ))}
              </select>
            </label>

            <label className="block text-sm">
              <span className="font-semibold text-emerald-950">Age (years)</span>
              <input
                type="number"
                min={0}
                max={120}
                value={profile.age}
                onChange={(e) => update('age', e.target.value)}
                className="mt-1 w-full rounded-xl border border-emerald-200 bg-white px-3 py-2 text-sm"
              />
            </label>

            <label className="block text-sm">
              <span className="font-semibold text-emerald-950">Gender</span>
              <select
                value={profile.gender}
                onChange={(e) => update('gender', e.target.value)}
                className="mt-1 w-full rounded-xl border border-emerald-200 bg-white px-3 py-2 text-sm"
              >
                <option value="male">Male</option>
                <option value="female">Female</option>
                <option value="other">Other</option>
              </select>
            </label>

            <label className="block text-sm">
              <span className="font-semibold text-emerald-950">Cultivable Land (hectares)</span>
              <input
                type="number"
                step="0.1"
                min={0}
                value={profile.land_hectares}
                onChange={(e) => update('land_hectares', e.target.value)}
                className="mt-1 w-full rounded-xl border border-emerald-200 bg-white px-3 py-2 text-sm"
              />
            </label>
          </div>

          <div className="grid grid-cols-1 gap-2.5 sm:grid-cols-2 lg:grid-cols-3">
            <ToggleField label="Lives in a rural area" checked={profile.is_rural} onChange={(v) => update('is_rural', v)} />
            <ToggleField label="Farmer / agricultural cultivator" checked={profile.is_farmer} onChange={(v) => update('is_farmer', v)} />
            <ToggleField label="Owns agricultural land" checked={profile.owns_land} onChange={(v) => update('owns_land', v)} />
            <ToggleField label="Has borewell / water source" checked={profile.has_water_source} onChange={(v) => update('has_water_source', v)} />
            <ToggleField label="Paid Income Tax last year" checked={profile.is_income_tax_payer} onChange={(v) => update('is_income_tax_payer', v)} />
            <ToggleField label="Regular govt / PSU employee" checked={profile.is_govt_employee} onChange={(v) => update('is_govt_employee', v)} />
            <ToggleField label="Covered under NPS / ESIC / EPFO" checked={profile.covered_by_nps_esic_epfo} onChange={(v) => update('covered_by_nps_esic_epfo', v)} />
            <ToggleField label="BPL / SECC deprived household" checked={profile.is_bpl_or_secc_deprived} onChange={(v) => update('is_bpl_or_secc_deprived', v)} />
            <ToggleField label="Houseless or kutcha house" checked={profile.is_kutcha_or_houseless} onChange={(v) => update('is_kutcha_or_houseless', v)} />
            <ToggleField label="Household already has LPG gas" checked={profile.is_existing_lpg_household} onChange={(v) => update('is_existing_lpg_household', v)} />
            <ToggleField label="Willing for MGNREGA manual work" checked={profile.willing_manual_work} onChange={(v) => update('willing_manual_work', v)} />
          </div>

          {error && <p className="text-sm text-red-700 font-medium">{error}</p>}

          <div className="flex flex-wrap gap-3">
            <button
              type="submit"
              disabled={loading}
              className="inline-flex items-center gap-2 rounded-xl bg-emerald-700 px-6 py-2.5 text-sm font-bold text-white shadow-sm hover:bg-emerald-800 transition disabled:opacity-60"
            >
              {loading ? <Loader2 className="h-4 w-4 animate-spin" /> : <ShieldCheck className="h-4 w-4" />}
              {t.runCheck}
            </button>
            <button
              type="button"
              onClick={() => {
                setProfile(EMPTY_PROFILE)
                setResults(null)
              }}
              className="rounded-xl border border-emerald-200 bg-white px-5 py-2.5 text-sm font-semibold text-emerald-900 hover:bg-emerald-50 transition"
            >
              {t.reset}
            </button>
          </div>
        </form>
      </div>

      {results && (
        <div className="grid grid-cols-1 gap-4 md:grid-cols-2">
          {results.map((r) => (
            <article
              key={r.scheme_id}
              className="rounded-2xl border border-emerald-100 bg-white p-5 shadow-sm flex flex-col justify-between gap-4"
            >
              <div>
                <div className="flex items-start justify-between gap-3">
                  <div>
                    <span className="text-[11px] font-semibold uppercase tracking-wide text-emerald-700">
                      {r.category} · {r.scope === 'state' ? 'State' : 'Central'}
                    </span>
                    <h3 className="text-base font-bold text-emerald-950">{r.name}</h3>
                  </div>
                  <span
                    className={`shrink-0 rounded-full border px-3 py-1 text-xs font-bold ${badgeStyle(r.status)}`}
                  >
                    {t.statusLabels[r.status] || r.status}
                  </span>
                </div>

                <div className="mt-3 space-y-1.5 text-xs">
                  {r.matched_rules.map((m, i) => (
                    <div key={`m-${i}`} className="flex items-start gap-2 text-emerald-800">
                      <CheckCircle2 className="h-3.5 w-3.5 shrink-0 mt-0.5 text-emerald-600" />
                      <span>{m.label}</span>
                    </div>
                  ))}
                  {r.failed_rules.map((f, i) => (
                    <div key={`f-${i}`} className="flex items-start gap-2 text-red-700">
                      <XCircle className="h-3.5 w-3.5 shrink-0 mt-0.5 text-red-500" />
                      <span>{f.label}</span>
                    </div>
                  ))}
                  {r.missing_fields.length > 0 && (
                    <div className="flex items-start gap-2 text-amber-800">
                      <HelpCircle className="h-3.5 w-3.5 shrink-0 mt-0.5 text-amber-500" />
                      <span>Missing info: {r.missing_fields.join(', ')}</span>
                    </div>
                  )}
                </div>
              </div>

              <div className="flex items-center justify-between gap-2 border-t border-emerald-100 pt-3">
                <button
                  type="button"
                  onClick={() => onOpenScheme(r.scheme_id)}
                  className="text-xs font-bold text-emerald-700 hover:text-emerald-900 underline underline-offset-2"
                >
                  {t.viewDetails}
                </button>
                <a
                  href={r.portal_url}
                  target="_blank"
                  rel="noreferrer"
                  className="inline-flex items-center gap-1 rounded-lg bg-emerald-50 px-2.5 py-1 text-xs font-semibold text-emerald-800 hover:bg-emerald-100"
                >
                  {t.officialPortal}
                  <ExternalLink className="h-3 w-3" />
                </a>
              </div>
            </article>
          ))}
        </div>
      )}
    </div>
  )
}
