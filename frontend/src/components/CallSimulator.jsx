import { useCallback, useEffect, useRef, useState } from 'react'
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
  Radio,
} from 'lucide-react'
import { api } from '../lib/api'
import { UI_TEXT } from '../lib/i18n'
import {
  getSpeechLangCode,
  getSpeechRecognitionCtor,
  speakBrowser,
  stopBrowserSpeech,
} from '../lib/speech'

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

// Natural pause allowance before submitting a spoken utterance (milliseconds)
const NATURAL_PAUSE_MS = 2200
// Echo-tail guard after TTS finishes before re-arming the microphone
const ECHO_COOLDOWN_MS = 450

function formatDuration(seconds) {
  const m = String(Math.floor(seconds / 60)).padStart(2, '0')
  const s = String(seconds % 60).padStart(2, '0')
  return `${m}:${s}`
}

function VoiceStateIndicator({ state, t, compact = false }) {
  if (state === 'idle') return null

  const bars = [0, 1, 2, 3]
  if (state === 'listening') {
    return (
      <div
        className={`inline-flex items-center gap-2 rounded-full border ${
          compact
            ? 'border-emerald-200 bg-emerald-50 px-3 py-1 text-xs font-bold text-emerald-800'
            : 'border-white/30 bg-white/15 px-3 py-1 text-xs font-bold text-white'
        }`}
        role="status"
        aria-live="polite"
      >
        <span className="inline-flex items-center gap-0.5 h-3.5" aria-hidden="true">
          {bars.map((i) => (
            <span
              key={i}
              className={`voice-bar w-0.5 rounded-full ${compact ? 'bg-emerald-600' : 'bg-emerald-200'}`}
              style={{ height: `${8 + (i % 2) * 5}px`, animationDelay: `${i * 0.14}s` }}
            />
          ))}
        </span>
        {t.listening}
      </div>
    )
  }

  if (state === 'thinking') {
    return (
      <div
        className={`inline-flex items-center gap-2 rounded-full border ${
          compact
            ? 'border-amber-200 bg-amber-50 px-3 py-1 text-xs font-bold text-amber-800'
            : 'border-white/30 bg-white/15 px-3 py-1 text-xs font-bold text-white'
        }`}
        role="status"
        aria-live="polite"
      >
        <span className="inline-flex items-center gap-1" aria-hidden="true">
          {[0, 1, 2].map((i) => (
            <span
              key={i}
              className={`thinking-dot h-1.5 w-1.5 rounded-full ${
                compact ? 'bg-amber-600' : 'bg-amber-200'
              }`}
              style={{ animationDelay: `${i * 0.18}s` }}
            />
          ))}
        </span>
        {t.thinking}
      </div>
    )
  }

  return (
    <div
      className={`inline-flex items-center gap-2 rounded-full border ${
        compact
          ? 'border-emerald-300 bg-emerald-100 px-3 py-1 text-xs font-bold text-emerald-900'
          : 'border-white/30 bg-white/20 px-3 py-1 text-xs font-bold text-white'
      }`}
      role="status"
      aria-live="polite"
    >
      <span className="inline-flex items-center gap-0.5 h-3.5" aria-hidden="true">
        {bars.map((i) => (
          <span
            key={i}
            className={`voice-bar w-1 rounded-full ${compact ? 'bg-emerald-700' : 'bg-white'}`}
            style={{ height: `${7 + ((i + 1) % 3) * 3}px`, animationDelay: `${i * 0.11}s` }}
          />
        ))}
      </span>
      {t.speaking}
    </div>
  )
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
  const [interimTranscript, setInterimTranscript] = useState('')
  const [voiceState, setVoiceState] = useState('idle') // 'idle' | 'listening' | 'thinking' | 'speaking'
  const [autoSpeak, setAutoSpeak] = useState(true)
  const [autoListen, setAutoListen] = useState(true)
  const [duration, setDuration] = useState(0)
  const [error, setError] = useState('')
  const [lastModes, setLastModes] = useState(null)

  const recognitionRef = useRef(null)
  const audioRef = useRef(null)
  const pauseTimerRef = useRef(null)
  const echoCooldownRef = useRef(null)
  const scrollRef = useRef(null)

  // Live mirrors so async speech/TTS callbacks never read stale React state
  const inCallRef = useRef(false)
  const sessionIdRef = useRef(null)
  const languageRef = useRef(language)
  const autoSpeakRef = useRef(autoSpeak)
  const autoListenRef = useRef(autoListen)
  const voiceStateRef = useRef('idle')
  const callGenRef = useRef(0)
  const finalBufferRef = useRef('')
  const interimBufferRef = useRef('')
  const sendTurnRef = useRef(null)

  const loading = voiceState === 'thinking'
  const listening = voiceState === 'listening'
  const speaking = voiceState === 'speaking'

  const setVoiceMode = useCallback((next) => {
    voiceStateRef.current = next
    setVoiceState(next)
  }, [])

  useEffect(() => {
    inCallRef.current = inCall
  }, [inCall])
  useEffect(() => {
    sessionIdRef.current = sessionId
  }, [sessionId])
  useEffect(() => {
    languageRef.current = language
  }, [language])
  useEffect(() => {
    autoSpeakRef.current = autoSpeak
  }, [autoSpeak])
  useEffect(() => {
    autoListenRef.current = autoListen
  }, [autoListen])

  const clearTimers = useCallback(() => {
    if (pauseTimerRef.current) {
      clearTimeout(pauseTimerRef.current)
      pauseTimerRef.current = null
    }
    if (echoCooldownRef.current) {
      clearTimeout(echoCooldownRef.current)
      echoCooldownRef.current = null
    }
  }, [])

  const stopRecognitionOnly = useCallback(() => {
    if (pauseTimerRef.current) {
      clearTimeout(pauseTimerRef.current)
      pauseTimerRef.current = null
    }
    const rec = recognitionRef.current
    if (rec) {
      // Detach handlers first so abort() cannot trigger stray callbacks or auto-restart
      rec.onstart = null
      rec.onresult = null
      rec.onerror = null
      rec.onend = null
      try {
        rec.abort()
      } catch {
        // already stopped
      }
      recognitionRef.current = null
    }
    finalBufferRef.current = ''
    interimBufferRef.current = ''
    setInterimTranscript('')
  }, [])

  const stopAudioOnly = useCallback(() => {
    stopBrowserSpeech()
    if (audioRef.current) {
      try {
        audioRef.current.pause()
        audioRef.current.src = ''
      } catch {
        // ignore
      }
      audioRef.current = null
    }
  }, [])

  const teardownVoice = useCallback(() => {
    clearTimers()
    stopRecognitionOnly()
    stopAudioOnly()
    setVoiceMode('idle')
  }, [clearTimers, stopRecognitionOnly, stopAudioOnly, setVoiceMode])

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
  }, [messages, voiceState, interimTranscript])

  // Stop mic and audio cleanly if user navigates away or closes the component
  useEffect(() => {
    return () => {
      callGenRef.current += 1
      inCallRef.current = false
      teardownVoice()
    }
  }, [teardownVoice])

  const startListening = useCallback(
    (langOverride = null) => {
      if (!inCallRef.current) return
      // Strict half-duplex guard: never open mic while AI is thinking or speaking
      if (voiceStateRef.current === 'thinking' || voiceStateRef.current === 'speaking') return

      const Ctor = getSpeechRecognitionCtor()
      if (!Ctor) {
        setError('Browser Speech Recognition is not supported here. Please type your question below.')
        return
      }

      stopRecognitionOnly()
      stopAudioOnly()
      setError('')

      const activeGen = callGenRef.current
      const rec = new Ctor()
      rec.lang = getSpeechLangCode(langOverride || languageRef.current)
      rec.continuous = true
      rec.interimResults = true
      rec.maxAlternatives = 1

      const flushUtterance = () => {
        if (callGenRef.current !== activeGen || !inCallRef.current) return
        if (voiceStateRef.current !== 'listening') return
        const spoken = `${finalBufferRef.current} ${interimBufferRef.current}`.replace(/\s+/g, ' ').trim()
        stopRecognitionOnly()
        if (spoken) {
          sendTurnRef.current?.(spoken)
        } else {
          setVoiceMode('idle')
        }
      }

      rec.onstart = () => {
        if (callGenRef.current !== activeGen || !inCallRef.current) {
          try {
            rec.abort()
          } catch {
            // ignore
          }
          return
        }
        setVoiceMode('listening')
      }

      rec.onresult = (ev) => {
        // Hard echo guard: ignore anything delivered outside listening state
        if (callGenRef.current !== activeGen || !inCallRef.current || voiceStateRef.current !== 'listening') {
          return
        }

        let interim = ''
        for (let i = ev.resultIndex; i < ev.results.length; i += 1) {
          const piece = ev.results[i][0]?.transcript || ''
          if (ev.results[i].isFinal) {
            finalBufferRef.current = `${finalBufferRef.current} ${piece}`.trim()
          } else {
            interim += ` ${piece}`
          }
        }
        interimBufferRef.current = interim.trim()
        const combined = `${finalBufferRef.current} ${interimBufferRef.current}`.replace(/\s+/g, ' ').trim()
        setInterimTranscript(combined)

        // Reset natural pause timer on every new spoken word so mid-sentence pauses don't cut off
        if (pauseTimerRef.current) clearTimeout(pauseTimerRef.current)
        if (combined) {
          pauseTimerRef.current = setTimeout(flushUtterance, NATURAL_PAUSE_MS)
        }
      }

      rec.onerror = (ev) => {
        if (callGenRef.current !== activeGen) return
        if (ev.error === 'no-speech' || ev.error === 'aborted') {
          stopRecognitionOnly()
          if (voiceStateRef.current === 'listening') setVoiceMode('idle')
          return
        }
        stopRecognitionOnly()
        setVoiceMode('idle')
        setError(`Microphone error (${ev.error}). You can type your message directly.`)
      }

      rec.onend = () => {
        if (callGenRef.current !== activeGen) return
        if (recognitionRef.current !== rec) return
        const buffered = `${finalBufferRef.current} ${interimBufferRef.current}`.replace(/\s+/g, ' ').trim()
        stopRecognitionOnly()
        if (buffered && inCallRef.current && voiceStateRef.current === 'listening') {
          sendTurnRef.current?.(buffered)
        } else if (voiceStateRef.current === 'listening') {
          setVoiceMode('idle')
        }
      }

      recognitionRef.current = rec
      try {
        rec.start()
      } catch (err) {
        stopRecognitionOnly()
        setVoiceMode('idle')
        setError(`Could not start microphone: ${err.message}`)
      }
    },
    [setVoiceMode, stopAudioOnly, stopRecognitionOnly]
  )

  const scheduleAutoListen = useCallback(
    (langOverride = null, genAtStart = callGenRef.current) => {
      if (echoCooldownRef.current) {
        clearTimeout(echoCooldownRef.current)
        echoCooldownRef.current = null
      }
      if (!inCallRef.current || !autoListenRef.current || callGenRef.current !== genAtStart) {
        setVoiceMode('idle')
        return
      }
      setVoiceMode('idle')
      // Echo-tail delay prevents the mic from capturing lingering speaker output
      echoCooldownRef.current = setTimeout(() => {
        echoCooldownRef.current = null
        if (
          inCallRef.current &&
          autoListenRef.current &&
          callGenRef.current === genAtStart &&
          voiceStateRef.current === 'idle'
        ) {
          startListening(langOverride)
        }
      }, ECHO_COOLDOWN_MS)
    },
    [setVoiceMode, startListening]
  )

  const playVoice = useCallback(
    async (text, lang) => {
      const genAtStart = callGenRef.current
      // Always close the microphone BEFORE playing AI audio
      stopRecognitionOnly()
      stopAudioOnly()

      if (!autoSpeakRef.current || !text || !inCallRef.current) {
        scheduleAutoListen(lang, genAtStart)
        return
      }

      setVoiceMode('speaking')

      const onFinished = () => {
        if (callGenRef.current !== genAtStart) return
        scheduleAutoListen(lang, genAtStart)
      }

      if (health?.integrations?.bhashini_voice?.mode === 'LIVE_BHASHINI') {
        try {
          const res = await api.bhashiniTTS(text, lang)
          if (callGenRef.current !== genAtStart || !inCallRef.current) return
          if (res.audio_base64) {
            const audio = new Audio(`data:audio/wav;base64,${res.audio_base64}`)
            audioRef.current = audio
            audio.onended = () => {
              audioRef.current = null
              onFinished()
            }
            audio.onerror = () => {
              audioRef.current = null
              onFinished()
            }
            await audio.play()
            return
          }
        } catch {
          // fall through to browser speech
        }
      }

      if (callGenRef.current !== genAtStart || !inCallRef.current) return
      speakBrowser(text, lang, onFinished)
    },
    [health, scheduleAutoListen, setVoiceMode, stopAudioOnly, stopRecognitionOnly]
  )

  const handleStartCall = async () => {
    const myGen = callGenRef.current + 1
    callGenRef.current = myGen
    teardownVoice()
    setError('')
    setVoiceMode('thinking')
    try {
      const res = await api.startCall(language, '+91-WEB-SIMULATOR')
      if (callGenRef.current !== myGen) return
      inCallRef.current = true
      sessionIdRef.current = res.session_id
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
      setVoiceMode('idle')
      setError(`Could not connect to GramAI backend: ${e.message}`)
    }
  }

  const handleEndCall = () => {
    callGenRef.current += 1
    inCallRef.current = false
    teardownVoice()
    setInCall(false)
  }

  const sendTurn = useCallback(
    async (text, dtmfDigit = null) => {
      if (!inCallRef.current || !sessionIdRef.current || voiceStateRef.current === 'thinking') return
      const trimmed = (text || '').trim()
      if (!trimmed && !dtmfDigit) return

      const myGen = callGenRef.current
      // Immediately silence mic & speaker before calling AI
      clearTimers()
      stopRecognitionOnly()
      stopAudioOnly()

      setError('')
      setInput('')
      setMessages((prev) => [
        ...prev,
        {
          role: 'user',
          text: dtmfDigit ? `[DTMF ${dtmfDigit}] ${trimmed === dtmfDigit ? '' : trimmed}` : trimmed,
        },
      ])
      setVoiceMode('thinking')

      try {
        const res = await api.sendCallTurn(sessionIdRef.current, trimmed || dtmfDigit, dtmfDigit)
        if (callGenRef.current !== myGen || !inCallRef.current) return
        if (res.language && res.language !== languageRef.current) {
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
        if (callGenRef.current !== myGen) return
        setVoiceMode('idle')
        setError(`Turn failed: ${e.message}`)
      }
    },
    [clearTimers, onLanguageChange, playVoice, setVoiceMode, stopAudioOnly, stopRecognitionOnly]
  )

  useEffect(() => {
    sendTurnRef.current = sendTurn
  }, [sendTurn])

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
    if (!inCall) return
    if (voiceStateRef.current === 'listening') {
      // Submitting immediately if user already spoke words; otherwise pause mic
      const buffered = `${finalBufferRef.current} ${interimBufferRef.current}`.replace(/\s+/g, ' ').trim()
      stopRecognitionOnly()
      if (buffered) {
        sendTurn(buffered)
      } else {
        setVoiceMode('idle')
      }
      return
    }
    // Interrupt speaking if user taps mic to talk
    if (voiceStateRef.current === 'speaking') {
      clearTimers()
      stopAudioOnly()
      setVoiceMode('idle')
    }
    if (voiceStateRef.current === 'thinking') return
    startListening(language)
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
              className={`flex h-16 w-16 items-center justify-center rounded-full bg-white/15 border border-white/25 transition ${
                inCall && voiceState !== 'idle' ? 'voice-pulse bg-white/25' : ''
              }`}
            >
              {listening ? (
                <Mic className="h-7 w-7 text-emerald-100" aria-hidden="true" />
              ) : speaking ? (
                <Volume2 className="h-7 w-7 text-white" aria-hidden="true" />
              ) : loading ? (
                <Loader2 className="h-7 w-7 text-white animate-spin" aria-hidden="true" />
              ) : (
                <Phone className="h-7 w-7 text-white" aria-hidden="true" />
              )}
            </div>
            <p className="mt-3 text-base font-bold tracking-tight">GramAI Toll-Free Assistant</p>
            <p className="text-xs text-emerald-100">SIMULATOR · Ordinary Phone Call Flow</p>

            <div className="mt-2.5 min-h-[28px] flex items-center justify-center">
              {inCall && voiceState !== 'idle' ? (
                <VoiceStateIndicator state={voiceState} t={t} />
              ) : (
                <span className="rounded-full bg-white/15 px-3 py-0.5 text-[11px] font-medium">
                  {voiceBadge}
                </span>
              )}
            </div>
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
                  disabled={loading}
                  className={`inline-flex h-11 w-11 items-center justify-center rounded-full transition disabled:opacity-50 ${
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
                    if (autoSpeak) {
                      stopAudioOnly()
                      if (voiceStateRef.current === 'speaking') {
                        scheduleAutoListen(language)
                      }
                    }
                    setAutoSpeak(!autoSpeak)
                  }}
                  className={`inline-flex h-11 w-11 items-center justify-center rounded-full transition ${
                    autoSpeak ? 'bg-white/25 text-white hover:bg-white/35' : 'bg-white/10 text-white/60 hover:bg-white/20'
                  }`}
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

        {/* Hands-free auto-listen toggle */}
        <label className="mt-3 flex items-center justify-between gap-2 rounded-xl border border-emerald-100 bg-emerald-50/50 px-3 py-2 text-xs cursor-pointer">
          <span className="inline-flex items-center gap-1.5 font-semibold text-emerald-900">
            <Radio className="h-3.5 w-3.5 text-emerald-700" aria-hidden="true" />
            <span>{t.handsFree}</span>
          </span>
          <input
            type="checkbox"
            checked={autoListen}
            onChange={(e) => {
              const checked = e.target.checked
              setAutoListen(checked)
              if (!checked) {
                if (echoCooldownRef.current) {
                  clearTimeout(echoCooldownRef.current)
                  echoCooldownRef.current = null
                }
              }
            }}
            className="h-4 w-4 accent-emerald-700 rounded"
          />
        </label>
        <p className="mt-1 px-1 text-[11px] text-slate-500">{t.handsFreeHint}</p>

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
        <div className="rounded-3xl border border-emerald-200 bg-white shadow-sm flex flex-col h-[520px]">
          <div className="flex flex-wrap items-center justify-between gap-2 border-b border-emerald-100 px-5 py-3">
            <div className="flex items-center gap-2.5">
              <Sparkles className="h-4 w-4 text-emerald-700" aria-hidden="true" />
              <h2 className="text-sm font-bold text-emerald-950">Live Voice Conversation</h2>
              {inCall && <VoiceStateIndicator state={voiceState} t={t} compact />}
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

            {/* Live caller utterance preview while speaking (allows natural pauses) */}
            {listening && (
              <div className="flex justify-end">
                <div className="max-w-[85%] rounded-2xl rounded-br-sm border border-dashed border-emerald-400 bg-emerald-50 px-4 py-2.5 text-sm text-emerald-950">
                  <div className="flex items-center gap-2 text-[11px] font-semibold text-emerald-700 mb-0.5">
                    <Mic className="h-3 w-3 animate-pulse" />
                    {t.listening}
                  </div>
                  <p>{interimTranscript || t.pauseNote}</p>
                </div>
              </div>
            )}

            {loading && (
              <div className="flex justify-start">
                <VoiceStateIndicator state="thinking" t={t} compact />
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
                  ? 'bg-emerald-700 text-white ring-2 ring-emerald-300'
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
