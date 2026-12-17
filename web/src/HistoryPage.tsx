import { useState } from "react"
import { History, Trash2, X } from "lucide-react"
import type { HistoryItem } from "./history"
import { LABELS, type Label } from "./labels"

const FILTERS: ("All" | Label)[] = ["All", "Safe", "Phishing", "Malware domain", "Not sure"]

// "5 min ago", "yesterday 14:05", "12 Dec 09:30"
function when(time: number) {
  const minutes = Math.round((Date.now() - time) / 60000)
  if (minutes < 1) return "just now"
  if (minutes < 60) return `${minutes} min ago`
  const date = new Date(time)
  const clock = date.toLocaleTimeString([], { hour: "2-digit", minute: "2-digit" })
  const today = new Date()
  if (date.toDateString() === today.toDateString()) return `today ${clock}`
  const yesterday = new Date(today.getTime() - 86400000)
  if (date.toDateString() === yesterday.toDateString()) return `yesterday ${clock}`
  return `${date.toLocaleDateString([], { day: "numeric", month: "short" })} ${clock}`
}

export default function HistoryPage({
  items,
  onOpen,
  onDelete,
  onClear,
}: {
  items: HistoryItem[]
  onOpen: (item: HistoryItem) => void
  onDelete: (id: string) => void
  onClear: () => void
}) {
  const [filter, setFilter] = useState<"All" | Label>("All")
  const shown = filter === "All" ? items : items.filter((item) => item.result.label === filter)
  const count = (f: "All" | Label) => (f === "All" ? items.length : items.filter((i) => i.result.label === f).length)

  return (
    <section className="mt-10 rounded-[2rem] bg-white p-5 shadow-[0_0_0_8px_rgba(255,255,255,0.35),0_24px_60px_rgba(30,64,175,0.25)] sm:p-6">
      <div className="flex items-center gap-3">
        <h2 className="text-xl font-bold text-slate-900">Checked links</h2>
        {items.length > 0 && (
          <button
            type="button"
            onClick={() => {
              if (confirm("Delete all checked links from this browser?")) onClear()
            }}
            className="ml-auto inline-flex items-center gap-1.5 rounded-full px-3 py-1.5 text-sm text-slate-600 transition hover:bg-red-50 hover:text-malware"
          >
            <Trash2 className="size-4" /> Clear all
          </button>
        )}
      </div>
      <p className="mt-1 text-sm text-slate-500">Saved only in this browser. The newest 100 checks are kept.</p>

      {items.length === 0 ? (
        <div className="mt-8 flex flex-col items-center py-10 text-center text-slate-500">
          <History className="size-10 text-slate-300" />
          <p className="mt-3">No links checked yet. Links you check will show up here.</p>
        </div>
      ) : (
        <>
          {/* Filter by answer */}
          <div className="mt-5 flex flex-wrap gap-2">
            {FILTERS.map((f) => (
              <button
                key={f}
                type="button"
                onClick={() => setFilter(f)}
                aria-pressed={filter === f}
                className={`rounded-full border px-3.5 py-1.5 text-sm transition ${
                  filter === f
                    ? "border-brand bg-brand text-white"
                    : "border-slate-200 bg-slate-50 text-slate-700 hover:border-brand hover:text-brand"
                }`}
              >
                {f} <span className={filter === f ? "text-white/80" : "text-slate-400"}>{count(f)}</span>
              </button>
            ))}
          </div>

          {/* One row per checked link; click to see the full result again */}
          <ul className="mt-4 divide-y divide-slate-100">
            {shown.map((item) => {
              const c = LABELS[item.result.label]
              const Icon = c.icon
              return (
                <li key={item.id} className="group flex items-center gap-2">
                  <button
                    type="button"
                    onClick={() => onOpen(item)}
                    className="flex min-w-0 flex-1 items-center gap-3 rounded-xl px-2 py-3 text-left transition hover:bg-slate-50"
                  >
                    <span className={`grid size-9 shrink-0 place-items-center rounded-full ring-1 ${c.tint}`}>
                      <Icon className={`size-5 ${c.color}`} strokeWidth={2.2} />
                    </span>
                    <span className="min-w-0 flex-1">
                      <span className="block truncate font-mono text-[15px] text-slate-800">{item.result.text}</span>
                      <span className="mt-0.5 block text-xs text-slate-500">
                        <span className={`font-semibold ${c.color}`}>{item.result.label}</span> · {when(item.checkedAt)}
                      </span>
                    </span>
                  </button>
                  <button
                    type="button"
                    onClick={() => onDelete(item.id)}
                    aria-label={`Delete ${item.result.text} from history`}
                    title="Delete"
                    className="grid size-9 shrink-0 place-items-center rounded-full text-slate-400 transition hover:bg-red-50 hover:text-malware"
                  >
                    <X className="size-4" />
                  </button>
                </li>
              )
            })}
          </ul>
          {shown.length === 0 && <p className="py-8 text-center text-slate-500">No “{filter}” links in your history.</p>}
        </>
      )}
    </section>
  )
}
