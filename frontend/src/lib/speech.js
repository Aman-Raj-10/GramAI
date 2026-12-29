import { LANGUAGES } from './i18n'

export function getSpeechRecognitionCtor() {
  if (typeof window === 'undefined') return null
  return window.SpeechRecognition || window.webkitSpeechRecognition || null
}

export function getSpeechLangCode(lang) {
  return LANGUAGES.find((l) => l.code === lang)?.speechCode || 'en-IN'
}

export function speakBrowser(text, lang = 'hi', onEnd) {
  if (typeof window === 'undefined' || !('speechSynthesis' in window)) {
    onEnd?.()
    return false
  }
  window.speechSynthesis.cancel()
  const utter = new SpeechSynthesisUtterance(text)
  const code = getSpeechLangCode(lang)
  utter.lang = code
  utter.rate = 0.95

  const voices = window.speechSynthesis.getVoices()
  const exact = voices.find((v) => v.lang.toLowerCase() === code.toLowerCase())
  const partial = voices.find((v) => v.lang.toLowerCase().startsWith(lang))
  if (exact || partial) {
    utter.voice = exact || partial
  }

  utter.onend = () => onEnd?.()
  utter.onerror = () => onEnd?.()
  window.speechSynthesis.speak(utter)
  return true
}

export function stopBrowserSpeech() {
  if (typeof window !== 'undefined' && 'speechSynthesis' in window) {
    window.speechSynthesis.cancel()
  }
}
