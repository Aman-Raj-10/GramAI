import { useState } from 'react'
import { Check, CheckCircle2, XCircle, HelpCircle, ExternalLink, Loader2 } from 'lucide-react'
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

function ToggleCard({ label, checked, onChange }) {
  return (
    <label
      className={`flex items-center gap-3 rounded-xl border px-3.5 py-3 text-sm cursor-pointer transition select-none ${
        checked
          ? 'border-[#0D7055]/40 bg-[#064E3B]/[0.03]'
          : 'border-black/10 bg-white hover:border-[#0D7055]/30'
      }`}
    >
      <span
        className={`flex h-5 w-5 shrink-0 items-center justify-center rounded-md border transition ${
          checked
            ? 'border-[#064E3B] bg-[#064E3B] text-white'
            : 'border-gray-300 bg-white'
        }`}
        aria-hidden="true"
      >
        {checked && <Check className="h-3.5 w-3.5 stroke-[3]" />}
      </span>
      <input
        type="checkbox"
        checked={Boolean(checked)}
        onChange={(e) => onChange(e.target.checked)}
        className="sr-only"
      />
      <span className="font-medium text-[#1F2937] leading-snug">{label}</span>
    </label>
  )
}

export default function EligibilityWizard({ language, onOpenScheme }) {
  const t = UI_TEXT[language] || UI_TEXT.en
  const f = t.eligFields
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
        {
          ...profile,
          age: profile.age === '' ? null : Number(profile.age),
          land_hectares: profile.land_hectares === '' ? null : Number(profile.land_hectares),
        },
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
    if (status === 'eligible' || status === 'likely_eligible') {
      return 'bg-[#064E3B]/10 text-[#064E3B] border-[#064E3B]/15'
    }
    if (status === 'not_eligible') {
      return 'bg-red-50 text-[#DC2626] border-red-200'
    }
    return 'bg-[#FFC857]/30 text-[#064E3B] border-[#FFC857]/60'
  }

  return (
    <div className="space-y-8">
      <div>
        <h1 className="text-2xl sm:text-[32px] font-extrabold tracking-tight text-[#111827]">
          {t.eligibilityTitle}
        </h1>
        <p className="mt-1 text-sm sm:text-base text-[#4B5563]">{t.eligibilityDesc}</p>
      </div>

      <form
        onSubmit={runCheck}
        className="rounded-[24px] border border-black/8 bg-white p-5 sm:p-7 space-y-6"
      >
        {/* Step 1: Basic info */}
        <div>
          <h2 className="text-sm sm:text-base font-extrabold text-[#111827] mb-3.5">
            {t.eligStep1}
          </h2>
          <div className="grid grid-cols-1 gap-4 sm:grid-cols-2 lg:grid-cols-4">
            <label className="block text-sm">
              <span className="font-semibold text-[#1F2937]">{f.state}</span>
              <select
                value={profile.state}
                onChange={(e) => update('state', e.target.value)}
                className="mt-1.5 w-full rounded-xl border border-black/15 bg-white px-3.5 py-2.5 text-sm text-[#111827] focus:border-[#0D7055] focus:outline-none"
              >
                {STATES.map((st) => (
                  <option key={st} value={st}>
                    {st}
                  </option>
                ))}
              </select>
            </label>

            <label className="block text-sm">
              <span className="font-semibold text-[#1F2937]">{f.age}</span>
              <input
                type="number"
                min={0}
                max={120}
                value={profile.age}
                onChange={(e) => update('age', e.target.value)}
                className="mt-1.5 w-full rounded-xl border border-black/15 bg-white px-3.5 py-2.5 text-sm text-[#111827] focus:border-[#0D7055] focus:outline-none"
              />
            </label>

            <label className="block text-sm">
              <span className="font-semibold text-[#1F2937]">{f.gender}</span>
              <select
                value={profile.gender}
                onChange={(e) => update('gender', e.target.value)}
                className="mt-1.5 w-full rounded-xl border border-black/15 bg-white px-3.5 py-2.5 text-sm text-[#111827] focus:border-[#0D7055] focus:outline-none"
              >
                <option value="male">{f.genderMale}</option>
                <option value="female">{f.genderFemale}</option>
                <option value="other">{f.genderOther}</option>
              </select>
            </label>

            <label className="block text-sm">
              <span className="font-semibold text-[#1F2937]">{f.land_hectares}</span>
              <input
                type="number"
                step="0.1"
                min={0}
                value={profile.land_hectares}
                onChange={(e) => update('land_hectares', e.target.value)}
                className="mt-1.5 w-full rounded-xl border border-black/15 bg-white px-3.5 py-2.5 text-sm text-[#111827] focus:border-[#0D7055] focus:outline-none"
              />
            </label>
          </div>
        </div>

        {/* Step 2: Checkboxes */}
        <div>
          <h2 className="text-sm sm:text-base font-extrabold text-[#111827] mb-3.5">
            {t.eligStep2}
          </h2>
          <div className="grid grid-cols-1 gap-2.5 sm:grid-cols-2 lg:grid-cols-3">
            <ToggleCard label={f.is_rural} checked={profile.is_rural} onChange={(v) => update('is_rural', v)} />
            <ToggleCard label={f.is_farmer} checked={profile.is_farmer} onChange={(v) => update('is_farmer', v)} />
            <ToggleCard label={f.owns_land} checked={profile.owns_land} onChange={(v) => update('owns_land', v)} />
            <ToggleCard label={f.has_water_source} checked={profile.has_water_source} onChange={(v) => update('has_water_source', v)} />
            <ToggleCard label={f.is_income_tax_payer} checked={profile.is_income_tax_payer} onChange={(v) => update('is_income_tax_payer', v)} />
            <ToggleCard label={f.is_govt_employee} checked={profile.is_govt_employee} onChange={(v) => update('is_govt_employee', v)} />
            <ToggleCard label={f.covered_by_nps_esic_epfo} checked={profile.covered_by_nps_esic_epfo} onChange={(v) => update('covered_by_nps_esic_epfo', v)} />
            <ToggleCard label={f.is_bpl_or_secc_deprived} checked={profile.is_bpl_or_secc_deprived} onChange={(v) => update('is_bpl_or_secc_deprived', v)} />
            <ToggleCard label={f.is_kutcha_or_houseless} checked={profile.is_kutcha_or_houseless} onChange={(v) => update('is_kutcha_or_houseless', v)} />
            <ToggleCard label={f.is_existing_lpg_household} checked={profile.is_existing_lpg_household} onChange={(v) => update('is_existing_lpg_household', v)} />
            <ToggleCard label={f.willing_manual_work} checked={profile.willing_manual_work} onChange={(v) => update('willing_manual_work', v)} />
          </div>
        </div>

        {error && <p className="text-sm font-semibold text-[#DC2626]">{error}</p>}

        <div className="flex flex-wrap items-center gap-3 pt-1">
          <button
            type="submit"
            disabled={loading}
            className="inline-flex items-center gap-2 rounded-full bg-[#FFC857] px-7 py-3 text-sm font-extrabold text-[#064E3B] hover:brightness-95 transition disabled:opacity-60"
          >
            {loading && <Loader2 className="h-4 w-4 animate-spin" />}
            {t.runCheck}
          </button>
          <button
            type="button"
            onClick={() => {
              setProfile(EMPTY_PROFILE)
              setResults(null)
              setError('')
            }}
            className="rounded-full border border-[#064E3B] bg-white px-6 py-3 text-sm font-bold text-[#064E3B] hover:bg-[#064E3B]/5 transition"
          >
            {t.reset}
          </button>
        </div>
      </form>

      {results && (
        <section className="space-y-4">
          <h2 className="text-xl sm:text-2xl font-extrabold tracking-tight text-[#111827]">
            {t.eligResultsTitle}
          </h2>
          <div className="grid grid-cols-1 gap-4 md:grid-cols-2">
            {results.map((r) => (
              <article
                key={r.scheme_id}
                className="rounded-2xl border border-black/8 bg-white p-5 flex flex-col justify-between gap-4"
              >
                <div>
                  <div className="flex items-start justify-between gap-3">
                    <div>
                      <span
                        className={`inline-flex items-center gap-1 rounded-full border px-2.5 py-0.5 text-[11px] font-bold ${badgeStyle(
                          r.status
                        )}`}
                      >
                        {t.statusLabels[r.status] || r.status}
                      </span>
                      <h3 className="mt-2.5 text-base font-extrabold text-[#111827]">{r.name}</h3>
                      <p className="mt-0.5 text-[11px] font-medium text-[#6B7280]">
                        {r.category} · {r.scope === 'state' ? t.stateScope : t.central}
                      </p>
                    </div>
                  </div>

                  <div className="mt-3 space-y-1.5 text-xs">
                    {r.matched_rules.map((m, i) => (
                      <div key={`m-${i}`} className="flex items-start gap-2 text-[#064E3B]">
                        <CheckCircle2 className="h-3.5 w-3.5 shrink-0 mt-0.5 text-[#0D7055]" />
                        <span>{m.label}</span>
                      </div>
                    ))}
                    {r.failed_rules.map((fr, i) => (
                      <div key={`f-${i}`} className="flex items-start gap-2 text-[#DC2626]">
                        <XCircle className="h-3.5 w-3.5 shrink-0 mt-0.5" />
                        <span>{fr.label}</span>
                      </div>
                    ))}
                    {r.missing_fields.length > 0 && (
                      <div className="flex items-start gap-2 text-[#6B7280]">
                        <HelpCircle className="h-3.5 w-3.5 shrink-0 mt-0.5 text-[#FFC857]" />
                        <span>
                          {t.missingInfo}: {r.missing_fields.join(', ')}
                        </span>
                      </div>
                    )}
                  </div>
                </div>

                <div className="flex flex-wrap items-center justify-between gap-2 border-t border-black/6 pt-3">
                  <button
                    type="button"
                    onClick={() => onOpenScheme(r.scheme_id)}
                    className="text-xs font-bold text-[#064E3B] underline underline-offset-2 hover:text-[#0D7055]"
                  >
                    {t.viewDetails}
                  </button>
                  <a
                    href={r.portal_url}
                    target="_blank"
                    rel="noreferrer"
                    className="inline-flex items-center gap-1 text-xs font-bold text-[#0D7055] hover:underline"
                  >
                    {t.officialPortal}
                    <ExternalLink className="h-3 w-3" />
                  </a>
                </div>
              </article>
            ))}
          </div>
          <p className="text-xs text-[#6B7280]">{t.eligDisclaimer}</p>
        </section>
      )}
    </div>
  )
}
