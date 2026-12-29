import { useEffect, useRef, useState } from 'react'
import {
  Phone,
  PhoneOff,
  Mic,
  MicOff,
  Send,
  Volume2,
  VolumeX,
  ExternalLink,
  UserCheck,
  Sparkles,
  CheckCircle2,
  AlertCircle,
  Loader2,
} from 'lucide-react'
import { api } from '../lib/api'
import { UI_TEXT } from '../lib/i18n'
import { getSpeechLangCode, getSpeechRecognitionCtor, speakBrowser, stopBrowserSpeech } from '../lib/speech'

const KEYPAD = [
  ['1', 'HI'],
  ['2', 'GU'],
  ['3', 'EN'],
  ['4', 'GHI'],
  ['5', 'JKL'],
  ['6', 'MNO'],
  ['7', 'PQRS'],
  ['8', 'TUV'],
  ['9', 'WXYZ'],
  ['*', ''],
  ['0', 'REP'],
  ['#', ''],
]

function formatDuration(seconds) {
  const m = String(Math.floor(seconds / 60)).padStart(2, '0')
  const s = String(seconds % 60).padStart(2, '0')
  return `${m}:${s}`
}

export default function CallSimulator({ language, onLanguageChange, health, onOpenScheme }) {
  const t = UI_TEXT[language] || UI_TEXT.en
  const [inCall, setInCall] = useState(false)
  const [sessionId, setSessionId] = useState(null)
  const [messages, setMessages] = useState([])
  const [quickOptions, setQuickOptions] = useState([])
  const [profile, setProfile] = useState({})
  const [sources, setSources] = useState([])
  const [eligibility, setEligibility] = useState([])
  const [input, setInput] = useState('')
  const [loading, setLoading] = useState(false)
  const [listening, setListening] = useState(false)
  const [autoSpeak, setAutoSpeak] = useState(true)
  const [speaking, setSpeaking] = useState(false)
  const [duration, setDuration] = useState(0)
  const [error, setError] = useState('')
  const [lastModes, setLastModes] = useState(null)

  const recognitionRef = useRef(null)
  const scrollRef = useRef(null)

  useEffect(() => {
    if (!inCall) {
      setDuration(0)
      return
    }
    const id = setInterval(() => setDuration((d) => d + 1), 1000)
    return () => clearInterval(id)
  }, [inCall])

  useEffect(() => {
    scrollRef.current?.scrollTo({ top: scrollRef.current.scrollHeight, behavior: 'smooth' })
  }, [messages, loading])

  useEffect(() => () => stopBrowserSpeech(), [])

  const playVoice = async (text, lang) => {
    if (!autoSpeak || !text) return
    setSpeaking(true)
    // If BHASHINI is configured live, try backend TTS first; otherwise use clearly labelled browser TTS
    if (health?.integrations?.bhashini_voice?.mode === 'LIVE_BHASHINI') {
      try {
        const res = await api.bhashiniTTS(text, lang)
        if (res.audio_base64) {
          const audio = new Audio(`data:audio/wav;base64,${res.audio_base64}`)
          audio.onended = () => setSpeaking(false)
          audio.onerror = () => setSpeaking(false)
          await audio.play()
          return
        }
      } catch {
        // fall through to browser speech
      }
    }
    speakBrowser(text, lang, () => setSpeaking(false))
  }

  const handleStartCall = async () => {
    setError('')
    setLoading(true)
    try {
      const res = await api.startCall(language, '+91-WEB-SIMULATOR')
      setSessionId(res.session_id)
      setInCall(true)
      setMessages([
        {
          role: 'assistant',
          text: res.reply_text,
          spoken: res.spoken_summary,
          language: res.language,
          aiMode: res.ai_mode,
          sources: res.sources || [],
          timestamp: res.timestamp,
        },
      ])
      setQuickOptions(res.quick_options || [])
      setProfile(res.extracted_profile || {})
      setSources([])
      setEligibility([])
      setLastModes({
        ai: res.ai_mode,
        voice: res.voice_mode,
        telephony: res.telephony_mode,
      })
      playVoice(res.spoken_summary, res.language)
    } catch (e) {
      setError(`Could not connect to GramAI backend: ${e.message}`)
    } finally {
      setLoading(false)
    }
  }

  const handleEndCall = () => {
    stopBrowserSpeech()
    recognitionRef.current?.stop()
    setInCall(false)
    setListening(false)
    setSpeaking(false)
  }

  const sendTurn = async (text, dtmfDigit = null) => {
    if (!inCall || !sessionId || loading) return
    const trimmed = (text || '').trim()
    if (!trimmed && !dtmfDigit) return

    setError('')
    setInput('')
    setMessages((prev) => [
      ...prev,
      { role: 'user', text: dtmfDigit ? `[DTMF ${dtmfDigit}] ${trimmed === dtmfDigit ? '' : trimmed}` : trimmed },
    ])
    setLoading(true)

    try {
      const res = await api.sendCallTurn(sessionId, trimmed || dtmfDigit, dtmfDigit)
      if (res.language && res.language !== language) {
        onLanguageChange(res.language)
      }
      setMessages((prev) => [
        ...prev,
        {
          role: 'assistant',
          text: res.reply_text,
          spoken: res.spoken_summary,
          language: res.language,
          aiMode: res.ai_mode,
          sources: res.sources || [],
          eligibility: res.eligibility_results || [],
          timestamp: res.timestamp,
        },
      ])
      setQuickOptions(res.quick_options || [])
      setProfile(res.extracted_profile || {})
      if (res.sources?.length) setSources(res.sources)
      if (res.eligibility_results?.length) setEligibility(res.eligibility_results)
      setLastModes({
        ai: res.ai_mode,
        voice: res.voice_mode,
        telephony: res.telephony_mode,
      })
      playVoice(res.spoken_summary, res.language)
    } catch (e) {
      setError(`Turn failed: ${e.message}`)
    } finally {
      setLoading(false)
    }
  }

  const handleKeypad = (digit) => {
    if (!inCall) return
    if (digit === '0') {
      const last = [...messages].reverse().find((m) => m.role === 'assistant')
      if (last) playVoice(last.spoken || last.text, last.language || language)
      return
    }
    if (['1', '2', '3'].includes(digit)) {
      sendTurn(digit, digit)
    }
  }

  const toggleMic = () => {
    if (listening) {
      recognitionRef.current?.stop()
      setListening(false)
      return
    }
    const Ctor = getSpeechRecognitionCtor()
    if (!Ctor) {
      setError('Browser Speech Recognition is not supported here. Please type your question below.')
      return
    }
    setError('')
    const rec = new Ctor()
    rec.lang = getSpeechLangCode(language)
    rec.interimResults = false
    rec.maxAlternatives = 1
    rec.onstart = () => setListening(true)
    rec.onend = () => setListening(false)
    rec.onerror = (ev) => {
      setListening(false)
      setError(`Microphone error (${ev.error}). You can type your message directly.`)
    }
    rec.onresult = (ev) => {
      const transcript = ev.results?.[0]?.[0]?.transcript || ''
      if (transcript) sendTurn(transcript)
    }
    recognitionRef.current = rec
    rec.start()
  }

  const voiceBadge =
    lastModes?.voice === 'LIVE_BHASHINI'
      ? 'Voice: BHASHINI ULCA Live'
      : 'Voice: Browser Web Speech API (Simulator)'

  return (
    <div className="grid grid-cols-1 gap-6 lg:grid-cols-12">
      {/* Left: Phone handset simulator */}
      <section
        className="lg:col-span-4 rounded-3xl border border-emerald-200 bg-white p-5 shadow-sm flex flex-col"
        aria-label="Interactive phone handset"
      >
        <div className="rounded-2xl bg-gradient-to-br from-emerald-900 to-emerald-700 p-5 text-white shadow-inner">
          <div className="flex items-center justify-between text-xs text-emerald-100">
            <span className="inline-flex items-center gap-1.5 font-medium">
              <span
                className={`h-2 w-2 rounded-full ${inCall ? 'bg-emerald-300 animate-pulse' : 'bg-white/50'}`}
              />
              {inCall ? t.calling : t.idle}
            </span>
            <span className="font-mono text-sm">{formatDuration(duration)}</span>
          </div>

          <div className="my-5 flex flex-col items-center text-center">
            <div
              className={`flex h-16 w-16 items-center justify-center rounded-full bg-white/15 border border-white/25 ${
                inCall && (speaking || listening || loading) ? 'voice-pulse' : ''
              }`}
            >
              <Phone className="h-7 w-7 text-white" aria-hidden="true" />
            </div>
            <p className="mt-3 text-base font-bold tracking-tight">GramAI Toll-Free Assistant</p>
            <p className="text-xs text-emerald-100">SIMULATOR · Ordinary Phone Call Flow</p>
            <span className="mt-2 rounded-full bg-white/15 px-3 py-0.5 text-[11px] font-medium">
              {voiceBadge}
            </span>
          </div>

          <div className="flex items-center justify-center gap-3">
            {!inCall ? (
              <button
                type="button"
                onClick={handleStartCall}
                disabled={loading}
                className="inline-flex items-center gap-2 rounded-full bg-white px-6 py-2.5 text-sm font-bold text-emerald-900 shadow hover:bg-emerald-50 transition disabled:opacity-60"
              >
                {loading ? <Loader2 className="h-4 w-4 animate-spin" /> : <Phone className="h-4 w-4" />}
                {t.startCall}
              </button>
            ) : (
              <>
                <button
                  type="button"
                  onClick={toggleMic}
                  className={`inline-flex h-11 w-11 items-center justify-center rounded-full transition ${
                    listening
                      ? 'bg-white text-emerald-800 ring-4 ring-emerald-300/60'
                      : 'bg-white/20 text-white hover:bg-white/30'
                  }`}
                  aria-label={listening ? t.listening : t.speak}
                  title={listening ? t.listening : t.speak}
                >
                  {listening ? <MicOff className="h-5 w-5" /> : <Mic className="h-5 w-5" />}
                </button>
                <button
                  type="button"
                  onClick={() => {
                    if (autoSpeak) stopBrowserSpeech()
                    setAutoSpeak(!autoSpeak)
                  }}
                  className="inline-flex h-11 w-11 items-center justify-center rounded-full bg-white/20 text-white hover:bg-white/30 transition"
                  aria-label={t.voiceAutoPlay}
                  title={t.voiceAutoPlay}
                >
                  {autoSpeak ? <Volume2 className="h-5 w-5" /> : <VolumeX className="h-5 w-5" />}
                </button>
                <button
                  type="button"
                  onClick={handleEndCall}
                  className="inline-flex items-center gap-1.5 rounded-full bg-red-600 px-4 py-2.5 text-xs font-bold text-white shadow hover:bg-red-700 transition"
                >
                  <PhoneOff className="h-4 w-4" />
                  {t.endCall}
                </button>
              </>
            )}
          </div>
        </div>

        {/* DTMF Keypad */}
        <div className="mt-4">
          <div className="flex items-center justify-between mb-2">
            <h3 className="text-xs font-bold uppercase tracking-wide text-emerald-900">{t.keypadTitle}</h3>
            <span className="text-[11px] text-slate-500">{t.keypadHint}</span>
          </div>
          <div className="grid grid-cols-3 gap-2">
            {KEYPAD.map(([digit, sub]) => (
              <button
                key={digit}
                type="button"
                disabled={!inCall || !['0', '1', '2', '3'].includes(digit)}
                onClick={() => handleKeypad(digit)}
                className="flex flex-col items-center justify-center rounded-xl border border-emerald-100 bg-emerald-50/50 py-2 text-emerald-950 transition hover:bg-emerald-100 disabled:opacity-45 disabled:hover:bg-emerald-50/50"
              >
                <span className="text-base font-bold leading-none">{digit}</span>
                <span className="mt-0.5 text-[10px] font-medium text-emerald-700">{sub || '—'}</span>
              </button>
            ))}
          </div>
        </div>
      </section>

      {/* Right: Live transcript, inputs & extracted profile */}
      <section className="lg:col-span-8 flex flex-col gap-4">
        <div className="rounded-3xl border border-emerald-200 bg-white shadow-sm flex flex-col h-[500px]">
          <div className="flex flex-wrap items-center justify-between gap-2 border-b border-emerald-100 px-5 py-3">
            <div className="flex items-center gap-2">
              <Sparkles className="h-4 w-4 text-emerald-700" aria-hidden="true" />
              <h2 className="text-sm font-bold text-emerald-950">Live Voice Conversation</h2>
            </div>
            <div className="flex items-center gap-2 text-[11px]">
              <span className="rounded-full bg-emerald-50 border border-emerald-200 px-2.5 py-0.5 font-semibold text-emerald-800">
                {lastModes?.ai === 'LIVE_GEMINI' ? 'AI: Gemini Live' : 'AI: Local RAG Fallback'}
              </span>
              <span className="rounded-full bg-slate-50 border border-slate-200 px-2.5 py-0.5 font-medium text-slate-700">
                {lastModes?.telephony === 'LIVE_EXOTEL' ? 'Exotel Live' : 'Channel: Web Simulator'}
              </span>
            </div>
          </div>

          <div ref={scrollRef} className="thin-scroll flex-1 overflow-y-auto p-5 space-y-4" aria-live="polite">
            {!inCall && messages.length === 0 && (
              <div className="flex h-full flex-col items-center justify-center text-center px-6">
                <div className="flex h-14 w-14 items-center justify-center rounded-2xl bg-emerald-50 text-emerald-700 mb-3">
                  <Phone className="h-7 w-7" />
                </div>
                <p className="text-base font-bold text-emerald-950">Simulate an Ordinary Farmer Phone Call</p>
                <p className="mt-1.5 max-w-md text-sm text-slate-600">
                  Press <strong>{t.startCall}</strong> to launch a multilingual call session in Hindi, Gujarati, or
                  English. Ask using your microphone or text — every answer is grounded in verified government records.
                </p>
              </div>
            )}

            {messages.map((msg, idx) => (
              <div
                key={idx}
                className={`flex ${msg.role === 'user' ? 'justify-end' : 'justify-start'}`}
              >
                <div
                  className={`max-w-[85%] rounded-2xl px-4 py-3 text-sm leading-relaxed shadow-sm ${
                    msg.role === 'user'
                      ? 'bg-emerald-700 text-white rounded-br-sm'
                      : 'bg-emerald-50/70 text-slate-900 border border-emerald-100 rounded-bl-sm'
                  }`}
                >
                  <p className="whitespace-pre-line">{msg.text.replace(/\*\*/g, '')}</p>
                  {msg.role === 'assistant' && msg.sources?.length > 0 && (
                    <div className="mt-2.5 flex flex-wrap gap-1.5 border-t border-emerald-200/70 pt-2">
                      {msg.sources.map((src, i) => (
                        <a
                          key={i}
                          href={src.portal_url}
                          target="_blank"
                          rel="noreferrer"
                          className="inline-flex items-center gap-1 rounded-full bg-white px-2.5 py-0.5 text-[11px] font-semibold text-emerald-800 border border-emerald-200 hover:bg-emerald-100"
                        >
                          {src.portal_name.split('(')[0].trim()}
                          <ExternalLink className="h-3 w-3" />
                        </a>
                      ))}
                    </div>
                  )}
                </div>
              </div>
            ))}

            {loading && (
              <div className="flex justify-start">
                <div className="inline-flex items-center gap-2 rounded-2xl bg-emerald-50 px-4 py-2.5 text-sm text-emerald-800 border border-emerald-100">
                  <Loader2 className="h-4 w-4 animate-spin" />
                  Searching verified schemes &amp; checking rules...
                </div>
              </div>
            )}
          </div>

          {error && (
            <div className="mx-5 mb-2 flex items-center gap-2 rounded-xl bg-red-50 border border-red-200 px-3 py-2 text-xs text-red-800">
              <AlertCircle className="h-4 w-4 shrink-0" />
              {error}
            </div>
          )}

          {/* Quick prompts */}
          {inCall && quickOptions.length > 0 && (
            <div className="border-t border-emerald-100 px-5 pt-2.5 pb-1 flex flex-wrap items-center gap-1.5">
              <span className="text-[11px] font-semibold text-emerald-900 mr-1">{t.quickPrompts}</span>
              {quickOptions.slice(0, 4).map((q, i) => (
                <button
                  key={i}
                  type="button"
                  disabled={loading}
                  onClick={() => sendTurn(q)}
                  className="rounded-full border border-emerald-200 bg-white px-2.5 py-1 text-[11px] font-medium text-emerald-800 hover:bg-emerald-50 transition"
                >
                  {q}
                </button>
              ))}
            </div>
          )}

          {/* Composer */}
          <form
            onSubmit={(e) => {
              e.preventDefault()
              sendTurn(input)
            }}
            className="flex items-center gap-2 border-t border-emerald-100 p-3"
          >
            <button
              type="button"
              disabled={!inCall || loading}
              onClick={toggleMic}
              className={`inline-flex shrink-0 items-center gap-1.5 rounded-xl px-3.5 py-2.5 text-xs font-bold transition disabled:opacity-40 ${
                listening
                  ? 'bg-red-600 text-white'
                  : 'bg-emerald-100 text-emerald-900 hover:bg-emerald-200'
              }`}
            >
              {listening ? <MicOff className="h-4 w-4" /> : <Mic className="h-4 w-4" />}
              <span className="hidden sm:inline">{listening ? t.listening : t.speak}</span>
            </button>
            <input
              type="text"
              value={input}
              onChange={(e) => setInput(e.target.value)}
              disabled={!inCall || loading}
              placeholder={inCall ? t.askPlaceholder : 'Start the call first to ask a question...'}
              className="flex-1 rounded-xl border border-emerald-200 bg-white px-4 py-2.5 text-sm text-slate-900 placeholder:text-slate-400 focus:border-emerald-600 focus:outline-none disabled:bg-slate-50"
            />
            <button
              type="submit"
              disabled={!inCall || loading || !input.trim()}
              className="inline-flex shrink-0 items-center gap-1.5 rounded-xl bg-emerald-700 px-4 py-2.5 text-sm font-bold text-white shadow-sm hover:bg-emerald-800 transition disabled:opacity-40"
            >
              <Send className="h-4 w-4" />
              <span className="hidden sm:inline">{t.send}</span>
            </button>
          </form>
        </div>

        {/* Caller profile + matched eligibility strip */}
        <div className="grid grid-cols-1 gap-4 md:grid-cols-2">
          <div className="rounded-2xl border border-emerald-100 bg-emerald-50/40 p-4">
            <div className="flex items-center gap-2 text-xs font-bold uppercase tracking-wide text-emerald-900 mb-2">
              <UserCheck className="h-4 w-4 text-emerald-700" />
              {t.detectedProfile}
            </div>
            {Object.keys(profile).length === 0 ? (
              <p className="text-xs text-slate-600">{t.noProfileYet}</p>
            ) : (
              <div className="flex flex-wrap gap-1.5">
                {Object.entries(profile).map(([k, v]) => (
                  <span
                    key={k}
                    className="rounded-lg bg-white border border-emerald-200 px-2.5 py-1 text-xs font-medium text-emerald-900"
                  >
                    <span className="text-slate-500">{k.replace(/_/g, ' ')}:</span> {String(v)}
                  </span>
                ))}
              </div>
            )}
          </div>

          <div className="rounded-2xl border border-emerald-100 bg-white p-4">
            <div className="flex items-center gap-2 text-xs font-bold uppercase tracking-wide text-emerald-900 mb-2">
              <CheckCircle2 className="h-4 w-4 text-emerald-700" />
              {t.matchedSources}
            </div>
            {eligibility.length === 0 && sources.length === 0 ? (
              <p className="text-xs text-slate-600">
                Retrieved schemes, rule-based eligibility statuses, and official `.gov.in` links appear here.
              </p>
            ) : (
              <div className="space-y-1.5">
                {eligibility.slice(0, 3).map((er) => (
                  <button
                    key={er.scheme_id}
                    type="button"
                    onClick={() => onOpenScheme(er.scheme_id)}
                    className="flex w-full items-center justify-between rounded-xl border border-emerald-100 bg-emerald-50/40 px-3 py-1.5 text-left text-xs hover:bg-emerald-50 transition"
                  >
                    <span className="font-semibold text-emerald-950">{er.short_name}</span>
                    <span
                      className={`rounded-full px-2 py-0.5 font-semibold ${
                        er.status === 'eligible'
                          ? 'bg-emerald-100 text-emerald-800'
                          : er.status === 'likely_eligible'
                          ? 'bg-amber-100 text-amber-800'
                          : er.status === 'not_eligible'
                          ? 'bg-red-100 text-red-700'
                          : 'bg-slate-100 text-slate-700'
                      }`}
                    >
                      {t.statusLabels[er.status] || er.status}
                    </span>
                  </button>
                ))}
              </div>
            )}
          </div>
        </div>
      </section>
    </div>
  )
}
