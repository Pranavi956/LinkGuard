import type { Result } from "./labels"

// The history is kept only in this browser (localStorage). Nothing is sent anywhere.
export type HistoryItem = { id: string; checkedAt: number; result: Result }

const KEY = "linkguard-history"
const MAX_ITEMS = 100 // keep the newest 100 checks

export function loadHistory(): HistoryItem[] {
  try {
    const saved = JSON.parse(localStorage.getItem(KEY) ?? "[]")
    return Array.isArray(saved) ? saved : []
  } catch {
    return [] // broken or missing data: start empty
  }
}

function save(items: HistoryItem[]) {
  localStorage.setItem(KEY, JSON.stringify(items))
  return items
}

// Add a new check at the top. Checking the same link again moves it to the top instead of repeating it.
export function addToHistory(items: HistoryItem[], result: Result): HistoryItem[] {
  const item = { id: `${Date.now()}-${Math.random().toString(36).slice(2, 8)}`, checkedAt: Date.now(), result }
  return save([item, ...items.filter((old) => old.result.text !== result.text)].slice(0, MAX_ITEMS))
}

export function removeFromHistory(items: HistoryItem[], id: string): HistoryItem[] {
  return save(items.filter((item) => item.id !== id))
}

export function clearHistory(): HistoryItem[] {
  return save([])
}
