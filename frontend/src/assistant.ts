import { useEffect, useState } from 'react'
import { type Health, getJson } from './api'

let enabled: Promise<boolean> | null = null

/** Whether the server has the optional Claude assistant (an API key) configured. */
export function useAssistantEnabled(): boolean {
  const [value, setValue] = useState(false)
  useEffect(() => {
    enabled ??= getJson<Health>('/api/health')
      .then((health) => health.llm_enabled)
      .catch(() => false)
    let current = true
    void enabled.then((result) => current && setValue(result))
    return () => {
      current = false
    }
  }, [])
  return value
}

/** The assistant language for an i18next language code. */
export function assistantLanguage(language: string): 'en' | 'de' {
  return language.startsWith('de') ? 'de' : 'en'
}
