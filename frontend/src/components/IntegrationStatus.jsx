import { useState } from 'react'
import { Radio, Cpu, Mic, PhoneOutgoing, AlertTriangle, CheckCircle2, Copy } from 'lucide-react'
import { api } from '../lib/api'

export default function IntegrationStatus({ health, language }) {
  const [phone, setPhone] = useState('+91')
  const [callResult, setCallResult] = useState(null)
  const [calling, setCalling] = useState(false)
  const [copied, setCopied] = useState('')

  const gemini = health?.integrations?.gemini
  const voice = health?.integrations?.bhashini_voice
  const exotel = health?.integrations?.exotel_telephony

  const cards = [
    {
      title: 'Gemini AI Reasoning',
      icon: Cpu,
      live: gemini?.mode === 'LIVE_GEMINI',
      modeLabel: gemini?.mode || 'UNKNOWN',
      desc:
        gemini?.mode === 'LIVE_GEMINI'
          ? `Connected to live Gemini model (${gemini?.model}), strictly grounded in retrieved official scheme JSON.`
          : 'GEMINI_API_KEY not set. Running clearly labelled LOCAL_RAG_FALLBACK using deterministic grounded synthesis.',
      envVars: ['GEMINI_API_KEY', 'GEMINI_MODEL'],
    },
    {
      title: 'BHASHINI ULCA Voice',
      icon: Mic,
      live: voice?.mode === 'LIVE_BHASHINI',
      modeLabel: voice?.mode || 'UNKNOWN',
      desc:
        voice?.mode === 'LIVE_BHASHINI'
          ? 'Live two-step ULCA getModelsPipeline + Dhruva inference pipeline enabled for Hindi, Gujarati, and English.'
          : 'BHASHINI keys not set. Simulator uses Browser Web Speech API / text input — zero fabricated server audio.',
      envVars: ['BHASHINI_USER_ID', 'BHASHINI_ULCA_API_KEY', 'BHASHINI_INFERENCE_API_KEY'],
    },
    {
      title: 'Exotel Telephony',
      icon: Radio,
      live: exotel?.mode === 'LIVE_EXOTEL',
      modeLabel: exotel?.mode || 'UNKNOWN',
      desc:
        exotel?.mode === 'LIVE_EXOTEL'
          ? `Live Exotel account connected (ExoPhone: ${exotel?.exophone}). Webhook endpoints ready for real PSTN calls.`
          : 'Exotel credentials not set. Running in SIMULATOR mode; real outbound calls are safely blocked (HTTP 503).',
      envVars: ['EXOTEL_API_KEY', 'EXOTEL_API_TOKEN', 'EXOTEL_ACCOUNT_SID', 'EXOTEL_EXOPHONE', 'PUBLIC_WEBHOOK_BASE_URL'],
    },
  ]

  const copyText = (val, key) => {
    navigator.clipboard?.writeText(val)
    setCopied(key)
    setTimeout(() => setCopied(''), 1500)
  }

  const handleOutbound = async (e) => {
    e.preventDefault()
    setCalling(true)
    setCallResult(null)
    try {
      const res = await api.triggerExotelOutbound(phone, language)
      setCallResult({ ok: true, data: res })
    } catch (err) {
      setCallResult({ ok: false, message: err.message })
    } finally {
      setCalling(false)
    }
  }

  return (
    <div className="space-y-6">
      <div className="grid grid-cols-1 gap-4 md:grid-cols-3">
        {cards.map((c) => {
          const Icon = c.icon
          return (
            <div key={c.title} className="rounded-2xl border border-emerald-200 bg-white p-5 shadow-sm flex flex-col justify-between gap-4">
              <div>
                <div className="flex items-center justify-between gap-2">
                  <div className="flex h-10 w-10 items-center justify-center rounded-xl bg-emerald-50 text-emerald-800">
                    <Icon className="h-5 w-5" />
                  </div>
                  <span
                    className={`rounded-full px-2.5 py-0.5 text-[11px] font-bold border ${
                      c.live
                        ? 'bg-emerald-100 text-emerald-900 border-emerald-200'
                        : 'bg-amber-50 text-amber-900 border-amber-200'
                    }`}
                  >
                    {c.modeLabel}
                  </span>
                </div>
                <h3 className="mt-3 text-base font-bold text-emerald-950">{c.title}</h3>
                <p className="mt-1.5 text-xs text-slate-600 leading-relaxed">{c.desc}</p>
              </div>
              <div className="flex flex-wrap gap-1">
                {c.envVars.map((v) => (
                  <code key={v} className="rounded bg-emerald-50 px-1.5 py-0.5 text-[10px] font-semibold text-emerald-900">
                    {v}
                  </code>
                ))}
              </div>
            </div>
          )
        })}
      </div>

      <div className="grid grid-cols-1 gap-5 lg:grid-cols-2">
        {/* Exotel webhook paths */}
        <div className="rounded-3xl border border-emerald-200 bg-white p-6 shadow-sm space-y-3">
          <h3 className="text-base font-bold text-emerald-950">Exotel Flow Builder Webhook Endpoints</h3>
          <p className="text-xs text-slate-600">
            Expose FastAPI over HTTPS (e.g. via ngrok during the hackathon) and paste these paths into your Exotel
            Passthru / Gather applets:
          </p>
          {[
            { key: 'passthru', label: 'Passthru Applet URL', val: exotel?.webhooks?.passthru_url || '<PUBLIC_WEBHOOK_BASE_URL>/api/exotel/passthru' },
            { key: 'gather', label: 'DTMF / Speech Gather URL', val: exotel?.webhooks?.gather_url || '<PUBLIC_WEBHOOK_BASE_URL>/api/exotel/gather' },
          ].map((item) => (
            <div key={item.key} className="rounded-xl border border-emerald-100 bg-emerald-50/40 p-3">
              <p className="text-[11px] font-semibold text-emerald-900">{item.label}</p>
              <div className="mt-1 flex items-center justify-between gap-2">
                <code className="truncate text-xs text-slate-800">{item.val}</code>
                <button
                  type="button"
                  onClick={() => copyText(item.val, item.key)}
                  className="inline-flex shrink-0 items-center gap-1 rounded-lg bg-white px-2 py-1 text-[11px] font-semibold text-emerald-800 border border-emerald-200 hover:bg-emerald-50"
                >
                  <Copy className="h-3 w-3" />
                  {copied === item.key ? 'Copied' : 'Copy'}
                </button>
              </div>
            </div>
          ))}
        </div>

        {/* Real outbound call trigger */}
        <div className="rounded-3xl border border-emerald-200 bg-white p-6 shadow-sm space-y-4">
          <div className="flex items-center gap-2">
            <PhoneOutgoing className="h-5 w-5 text-emerald-700" />
            <h3 className="text-base font-bold text-emerald-950">Trigger Real Exotel Outbound Call</h3>
          </div>
          <p className="text-xs text-slate-600">
            Calls the real Exotel REST API when configured. If credentials are missing, the server returns HTTP 503 so
            no call is ever faked.
          </p>
          <form onSubmit={handleOutbound} className="flex flex-col gap-2 sm:flex-row">
            <input
              type="tel"
              value={phone}
              onChange={(e) => setPhone(e.target.value)}
              placeholder="+919876543210"
              className="flex-1 rounded-xl border border-emerald-200 px-3.5 py-2 text-sm"
            />
            <button
              type="submit"
              disabled={calling}
              className="rounded-xl bg-emerald-700 px-5 py-2 text-sm font-bold text-white hover:bg-emerald-800 transition disabled:opacity-50"
            >
              {calling ? 'Calling...' : 'Place Call'}
            </button>
          </form>

          {callResult && (
            <div
              className={`rounded-xl border p-3 text-xs flex items-start gap-2 ${
                callResult.ok
                  ? 'bg-emerald-50 border-emerald-200 text-emerald-900'
                  : 'bg-amber-50 border-amber-200 text-amber-950'
              }`}
            >
              {callResult.ok ? (
                <CheckCircle2 className="h-4 w-4 shrink-0 mt-0.5 text-emerald-700" />
              ) : (
                <AlertTriangle className="h-4 w-4 shrink-0 mt-0.5 text-amber-600" />
              )}
              <span>
                {callResult.ok
                  ? `Live Exotel call initiated (CallSid: ${callResult.data?.call_sid}).`
                  : callResult.message}
              </span>
            </div>
          )}
        </div>
      </div>
    </div>
  )
}
