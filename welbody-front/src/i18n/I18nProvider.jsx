import { createContext, useCallback, useContext, useEffect, useMemo, useState } from 'react'
import { LANGUAGES, STRINGS } from './strings'

const I18nContext = createContext(null)
const STORAGE_KEY = 'wb_lang'

function initialLanguage() {
  const saved = localStorage.getItem(STORAGE_KEY)
  if (saved && STRINGS[saved]) return saved
  const browser = (navigator.language || 'en').slice(0, 2)
  return STRINGS[browser] ? browser : 'en'
}

export function I18nProvider({ children }) {
  const [lang, setLangState] = useState(initialLanguage)

  useEffect(() => { document.documentElement.lang = lang }, [lang])

  const setLang = useCallback((code) => {
    if (!STRINGS[code]) return
    localStorage.setItem(STORAGE_KEY, code)
    setLangState(code)
  }, [])

  const t = useCallback((key, vars) => {
    const text = STRINGS[lang]?.[key] ?? STRINGS.en[key] ?? key
    return vars ? text.replace(/\{(\w+)\}/g, (m, name) => (name in vars ? String(vars[name]) : m)) : text
  }, [lang])

  const value = useMemo(() => ({ lang, setLang, t, languages: LANGUAGES }), [lang, setLang, t])
  return <I18nContext.Provider value={value}>{children}</I18nContext.Provider>
}

// eslint-disable-next-line react-refresh/only-export-components
export function useT() {
  const ctx = useContext(I18nContext)
  if (!ctx) throw new Error('useT must be used inside I18nProvider')
  return ctx
}

export function LanguageSelect({ className = '', dark = false }) {
  const { lang, setLang, t, languages } = useT()
  return (
    <label className={`inline-flex items-center gap-1.5 text-sm ${className}`}>
      <span className="sr-only">{t('header.language')}</span>
      <select value={lang} onChange={(e) => setLang(e.target.value)} aria-label={t('header.language')}
        className={`rounded-lg border px-2 py-1 text-sm focus:outline-none focus:ring-2 ${dark
          ? 'border-white/20 bg-[#0b1a3c] text-white focus:ring-[#2fa9f6]/40'
          : 'border-slate-200 bg-white text-slate-700 focus:ring-primary-500/30'}`}>
        {languages.map((l) => <option key={l.code} value={l.code}>{l.label}</option>)}
      </select>
    </label>
  )
}
