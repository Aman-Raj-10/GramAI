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
      ? 'Voice: BHASHINI'
      : 'Browser Web Speech API'

  const topMatchedScheme = eligibility[0] || null
  const formatProfileValue = (val) => {
    if (typeof val === 'boolean') return val ? t.yes : t.no
    return String(val)
  }

  const profileRows = [
    ['age', profile.age],
    ['state', profile.state],
    ['land_hectares', profile.land_hectares],
  ]
  const extraProfileEntries = Object.entries(profile).filter(
    ([k]) => !['age', 'state', 'land_hectares'].includes(k)
  )

  return (
    <div className="space-y-5">
      <div className="grid grid-cols-1 gap-5 lg:grid-cols-12">
        {/* Left: Dark forest-green handset card */}
        <section
          className="lg:col-span-4 rounded-[24px] bg-[#0B3D2E] p-5 text-white flex flex-col justify-between"
          aria-label="Interactive phone handset"
        >
          <div>
            {/* Status + Timer */}
            <div className="flex items-center justify-between text-xs text-white/80">
              <span className="inline-flex items-center gap-1.5 font-semibold">
                <span
                  className={`h-2 w-2 rounded-full ${inCall ? 'bg-[#FFC857] animate-pulse' : 'bg-white/40'}`}
                  aria-hidden="true"
                />
                {inCall ? t.calling : t.idle}
              </span>
              <span className="font-mono text-sm font-semibold text-white">{formatDuration(duration)}</span>
            </div>

            {/* Golden voice avatar + state OR Start Call button */}
            <div className="my-5 flex flex-col items-center text-center">
              {!inCall ? (
                <>
                  <button
                    type="button"
                    onClick={handleStartCall}
                    disabled={loading}
                    className="inline-flex w-full items-center justify-center gap-2 rounded-full bg-[#FFC857] px-6 py-3.5 text-base font-extrabold text-[#064E3B] hover:brightness-95 transition disabled:opacity-60"
                  >
                    {loading ? <Loader2 className="h-5 w-5 animate-spin" /> : <Phone className="h-5 w-5" />}
                    {t.startCall}
                  </button>
                  <p className="mt-3 text-sm font-bold text-white">{t.assistantName}</p>
                  <p className="mt-0.5 text-[11px] text-white/70">{t.simulatorTag}</p>
                  <p className="mt-2 rounded-full bg-white/10 px-3 py-0.5 text-[11px] font-medium text-white/85">
                    {voiceBadge}
                  </p>
                </>
              ) : (
                <>
                  <div
                    className={`flex h-16 w-16 items-center justify-center rounded-full bg-[#FFC857] text-[#064E3B] transition ${
                      voiceState !== 'idle' ? 'voice-pulse' : ''
                    }`}
                  >
                    {listening ? (
                      <Mic className="h-7 w-7" aria-hidden="true" />
                    ) : speaking ? (
                      <Volume2 className="h-7 w-7" aria-hidden="true" />
                    ) : loading ? (
                      <Loader2 className="h-7 w-7 animate-spin" aria-hidden="true" />
                    ) : (
                      <Phone className="h-7 w-7" aria-hidden="true" />
                    )}
                  </div>
                  <p className="mt-3 text-base font-bold text-white">
                    {voiceState === 'speaking'
                      ? t.speaking
                      : voiceState === 'listening'
                      ? t.listening
                      : voiceState === 'thinking'
                      ? t.thinking
                      : t.assistantName}
                  </p>
                  <p className="mt-0.5 text-[11px] text-white/70">{t.simulatorTag}</p>

                  {/* Active controls: Mic + Speaker */}
                  <div className="mt-3.5 flex items-center justify-center gap-2.5">
                    <button
                      type="button"
                      onClick={toggleMic}
                      disabled={loading}
                      className={`inline-flex h-10 w-10 items-center justify-center rounded-full transition disabled:opacity-50 ${
                        listening
                          ? 'bg-[#FFC857] text-[#064E3B]'
                          : 'bg-white/15 text-white hover:bg-white/25'
                      }`}
                      aria-label={listening ? t.listening : t.speak}
                      title={listening ? t.listening : t.speak}
                    >
                      {listening ? <MicOff className="h-4 w-4" /> : <Mic className="h-4 w-4" />}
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
                      className={`inline-flex h-10 w-10 items-center justify-center rounded-full transition ${
                        autoSpeak ? 'bg-white/20 text-white hover:bg-white/30' : 'bg-white/10 text-white/55 hover:bg-white/20'
                      }`}
                      aria-label={t.voiceAutoPlay}
                      title={t.voiceAutoPlay}
                    >
                      {autoSpeak ? <Volume2 className="h-4 w-4" /> : <VolumeX className="h-4 w-4" />}
                    </button>
                  </div>
                </>
              )}
            </div>

            {/* Keypad hint */}
            <p className="mb-2 text-center text-[11px] font-medium text-white/75">
              {t.keypadHint}
            </p>

            {/* 3x4 DTMF Keypad */}
            <div className="grid grid-cols-3 gap-2">
              {KEYPAD.map(([digit, sub]) => {
                const isActiveLangDigit =
                  inCall &&
                  ((digit === '1' && language === 'hi') ||
                    (digit === '2' && language === 'gu') ||
                    (digit === '3' && language === 'en'))
                const isDisabled = !inCall || !['0', '1', '2', '3'].includes(digit)
                return (
                  <button
                    key={digit}
                    type="button"
                    disabled={isDisabled}
                    onClick={() => handleKeypad(digit)}
                    className={`flex flex-col items-center justify-center rounded-xl py-2.5 transition ${
                      isActiveLangDigit
                        ? 'bg-[#FFC857] text-[#064E3B] font-extrabold'
                        : 'bg-white/10 text-white hover:bg-white/20 disabled:opacity-45 disabled:hover:bg-white/10'
                    }`}
                  >
                    <span className="text-base font-bold leading-none">{digit}</span>
                    {sub && (
                      <span
                        className={`mt-0.5 text-[10px] font-semibold ${
                          isActiveLangDigit ? 'text-[#064E3B]/80' : 'text-white/60'
                        }`}
                      >
                        {sub}
                      </span>
                    )}
                  </button>
                )
              })}
            </div>
          </div>

          <div className="mt-4 space-y-3">
            {/* Red End Call button during active call */}
            {inCall && (
              <button
                type="button"
                onClick={handleEndCall}
                className="flex w-full items-center justify-center gap-2 rounded-full bg-[#DC2626] px-5 py-2.5 text-sm font-bold text-white hover:bg-red-700 transition"
              >
                <PhoneOff className="h-4 w-4" />
                {t.endCall}
              </button>
            )}

            {/* Auto-listen checkbox */}
            <label className="flex items-center justify-center gap-2.5 pt-1 text-xs font-medium text-white/90 cursor-pointer">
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
                className="h-4 w-4 accent-[#FFC857] rounded"
              />
              <span>{t.handsFree}</span>
            </label>
          </div>
        </section>

        {/* Right: White Live Conversation Card */}
        <section className="lg:col-span-8 rounded-[24px] border border-black/8 bg-white flex flex-col min-h-[470px] lg:h-[520px]">
          <div className="flex flex-wrap items-center justify-between gap-2 border-b border-black/6 px-5 py-3.5">
            <div className="flex items-center gap-2.5">
              <h2 className="text-sm font-extrabold text-[#111827]">{t.liveConversation}</h2>
              {inCall && <VoiceStateIndicator state={voiceState} t={t} compact />}
            </div>
            <div className="flex flex-wrap items-center gap-1.5 text-[11px]">
              <span className="rounded-full bg-[#F4F3EB] px-2.5 py-0.5 font-semibold text-[#064E3B]">
                {lastModes?.ai === 'LIVE_GEMINI' ? 'Gemini AI' : 'Local RAG Fallback'}
              </span>
              <span className="rounded-full bg-[#F4F3EB] px-2.5 py-0.5 font-medium text-[#4B5563]">
                {lastModes?.telephony === 'LIVE_EXOTEL' ? 'Exotel Live' : 'Web Simulator'}
              </span>
            </div>
          </div>

          <div ref={scrollRef} className="thin-scroll flex-1 overflow-y-auto p-5 space-y-4" aria-live="polite">
            {!inCall && messages.length === 0 && (
              <div className="flex h-full flex-col items-center justify-center text-center px-4 py-10">
                <p className="text-lg font-extrabold text-[#111827]">{t.emptyCallTitle}</p>
                <p className="mt-2 max-w-md text-sm text-[#4B5563] leading-relaxed">
                  {t.emptyCallSubtitle}
                </p>
              </div>
            )}

            {messages.map((msg, idx) => (
              <div
                key={idx}
                className={`flex ${msg.role === 'user' ? 'justify-end' : 'justify-start'}`}
              >
                <div
                  className={`max-w-[85%] rounded-2xl px-4 py-3 text-sm leading-relaxed ${
                    msg.role === 'user'
                      ? 'bg-[#0D7055] text-white rounded-br-sm font-medium'
                      : 'bg-[#F4F3EB] text-[#111827] rounded-bl-sm'
                  }`}
                >
                  <p className="whitespace-pre-line">{msg.text.replace(/\*\*/g, '')}</p>
                  {msg.role === 'assistant' && msg.sources?.length > 0 && (
                    <div className="mt-2.5 flex flex-wrap gap-1.5 border-t border-black/8 pt-2">
                      {msg.sources.map((src, i) => (
                        <a
                          key={i}
                          href={src.portal_url}
                          target="_blank"
                          rel="noreferrer"
                          className="inline-flex items-center gap-1 rounded-full bg-white px-2.5 py-0.5 text-[11px] font-semibold text-[#064E3B] border border-black/10 hover:bg-[#064E3B]/5"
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

            {/* Live caller utterance preview while speaking */}
            {listening && (
              <div className="flex justify-end">
                <div className="max-w-[85%] rounded-2xl rounded-br-sm border border-dashed border-[#0D7055] bg-[#0D7055]/8 px-4 py-2.5 text-sm text-[#064E3B]">
                  <div className="flex items-center gap-2 text-[11px] font-bold text-[#0D7055] mb-0.5">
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
            <div className="mx-5 mb-2 flex items-center gap-2 rounded-xl bg-red-50 border border-red-200 px-3 py-2 text-xs text-[#DC2626]">
              <AlertCircle className="h-4 w-4 shrink-0" />
              {error}
            </div>
          )}

          {/* Suggested question chips */}
          {inCall && quickOptions.length > 0 && (
            <div className="border-t border-black/6 px-5 pt-2.5 pb-1 flex flex-wrap items-center gap-1.5">
              {quickOptions.slice(0, 4).map((q, i) => (
                <button
                  key={i}
                  type="button"
                  disabled={loading}
                  onClick={() => sendTurn(q)}
                  className="rounded-full bg-[#F4F3EB] px-3 py-1 text-xs font-medium text-[#064E3B] hover:bg-[#064E3B]/10 transition"
                >
                  {q}
                </button>
              ))}
            </div>
          )}

          {/* Composer: pill input + golden Speak + dark-green Send */}
          <form
            onSubmit={(e) => {
              e.preventDefault()
              sendTurn(input)
            }}
            className="flex items-center gap-2 border-t border-black/6 p-3.5"
          >
            <input
              type="text"
              value={input}
              onChange={(e) => setInput(e.target.value)}
              disabled={!inCall || loading}
              placeholder={inCall ? t.askPlaceholder : t.askPlaceholderIdle}
              className="flex-1 min-w-0 rounded-full border border-black/15 bg-white px-4 py-2.5 text-sm text-[#111827] placeholder:text-gray-400 focus:border-[#0D7055] focus:outline-none disabled:bg-[#F4F3EB]/60"
            />
            <button
              type="button"
              disabled={!inCall || loading}
              onClick={toggleMic}
              className={`inline-flex shrink-0 items-center gap-1.5 rounded-full px-4 py-2.5 text-xs sm:text-sm font-bold transition disabled:opacity-45 ${
                listening
                  ? 'bg-[#DC2626] text-white'
                  : 'bg-[#FFC857] text-[#064E3B] hover:brightness-95'
              }`}
            >
              {listening ? <MicOff className="h-4 w-4" /> : <Mic className="h-4 w-4" />}
              <span>{listening ? t.listening : t.speak}</span>
            </button>
            <button
              type="submit"
              disabled={!inCall || loading || !input.trim()}
              className="inline-flex shrink-0 items-center gap-1.5 rounded-full bg-[#064E3B] px-4 py-2.5 text-xs sm:text-sm font-bold text-white hover:bg-[#0D7055] transition disabled:opacity-40"
            >
              <Send className="h-4 w-4" />
              <span className="hidden sm:inline">{t.send}</span>
            </button>
          </form>
        </section>
      </div>

      {/* Three real-data summary cards: Caller profile | Matched schemes | Documents checklist (no fake SMS) */}
      <div className="grid grid-cols-1 gap-4 md:grid-cols-3">
        {/* Caller profile */}
        <div className="rounded-2xl border border-black/8 bg-white p-5">
          <h3 className="text-sm font-extrabold text-[#111827] mb-3">{t.detectedProfile}</h3>
          <div className="divide-y divide-black/6 text-xs">
            {profileRows.map(([key, val]) => (
              <div key={key} className="flex items-center justify-between py-2">
                <span className="text-[#4B5563]">{t.profileLabels[key] || key}</span>
                <span className={val !== undefined && val !== null && val !== '' ? 'font-bold text-[#111827]' : 'text-gray-400'}>
                  {val !== undefined && val !== null && val !== '' ? formatProfileValue(val) : t.notAskedYet}
                </span>
              </div>
            ))}
            {extraProfileEntries.slice(0, 3).map(([k, v]) => (
              <div key={k} className="flex items-center justify-between py-2">
                <span className="text-[#4B5563]">{t.profileLabels[k] || k.replace(/_/g, ' ')}</span>
                <span className="font-bold text-[#111827]">{formatProfileValue(v)}</span>
              </div>
            ))}
          </div>
          {Object.keys(profile).length === 0 && (
            <p className="mt-2 text-[11px] text-[#6B7280]">{t.noProfileYet}</p>
          )}
        </div>

        {/* Matched schemes */}
        <div className="rounded-2xl border border-black/8 bg-white p-5">
          <h3 className="text-sm font-extrabold text-[#111827] mb-3">{t.matchedSources}</h3>
          {eligibility.length === 0 ? (
            <p className="text-xs text-[#6B7280] leading-relaxed">{t.noMatchedYet}</p>
          ) : (
            <div className="divide-y divide-black/6">
              {eligibility.slice(0, 4).map((er) => (
                <button
                  key={er.scheme_id}
                  type="button"
                  onClick={() => onOpenScheme(er.scheme_id)}
                  className="flex w-full items-center justify-between gap-2 py-2.5 text-left text-xs hover:text-[#0D7055] transition"
                >
                  <span className="font-bold text-[#064E3B] underline-offset-2 hover:underline truncate">
                    {er.short_name}
                  </span>
                  <span
                    className={`shrink-0 rounded-full px-2 py-0.5 text-[11px] font-bold ${
                      er.status === 'eligible' || er.status === 'likely_eligible'
                        ? 'bg-[#064E3B]/10 text-[#064E3B]'
                        : er.status === 'not_eligible'
                        ? 'bg-red-50 text-[#DC2626]'
                        : 'bg-[#FFC857]/30 text-[#064E3B]'
                    }`}
                  >
                    {t.statusLabels[er.status] || er.status}
                  </span>
                </button>
              ))}
            </div>
          )}
        </div>

        {/* Honest Documents Checklist (replaces fake SMS section) */}
        <div className="rounded-2xl border border-black/8 bg-white p-5 flex flex-col justify-between">
          <div>
            <h3 className="text-sm font-extrabold text-[#111827] mb-3">{t.docsChecklistTitle}</h3>
            {topMatchedScheme && topMatchedScheme.documents?.length > 0 ? (
              <div className="rounded-xl bg-[#F4F3EB] p-3.5 text-xs space-y-1.5">
                <p className="font-bold text-[#064E3B]">{topMatchedScheme.short_name}</p>
                <ul className="space-y-1 text-[#374151] list-disc pl-4">
                  {topMatchedScheme.documents.slice(0, 4).map((doc, i) => (
                    <li key={i}>{doc}</li>
                  ))}
                </ul>
              </div>
            ) : (
              <p className="text-xs text-[#6B7280] leading-relaxed">{t.docsChecklistEmpty}</p>
            )}
          </div>
          {topMatchedScheme && (
            <button
              type="button"
              onClick={() => onOpenScheme(topMatchedScheme.scheme_id)}
              className="mt-3 w-full rounded-full bg-[#064E3B] px-4 py-2 text-xs font-bold text-white hover:bg-[#0D7055] transition"
            >
              {t.viewDetails}
            </button>
          )}
        </div>
      </div>
    </div>
  )
}
