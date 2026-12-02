export interface Health {
  status: string
  version: string
  llm_enabled: boolean
}

export interface FormatDetails {
  id: string
  min_main_deck: number
  max_sideboard: number
  max_copies: number
  rarity: string | null
  rotating: boolean
  official_url: string
  banned: string[]
  restricted: string[]
  legal_card_count: number
}

export interface FormatList {
  rules_updated: string
  banned_list_url: string
  formats: FormatDetails[]
}

export async function getJson<T>(url: string): Promise<T> {
  const response = await fetch(url)
  if (!response.ok) throw new Error(`${response.status} ${response.statusText}`)
  return (await response.json()) as T
}
