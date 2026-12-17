import { useEffect, useRef, useState } from "react"
import { AnimatePresence, motion } from "motion/react"
import { History, Loader2, SearchCheck, SendHorizontal, ShieldCheck, Sparkles, X } from "lucide-react"
import SloshGauge from "./SloshGauge"
import HistoryPage from "./HistoryPage"
import { addToHistory, clearHistory, loadHistory, removeFromHistory, type HistoryItem } from "./history"
import { LABELS, type ClassName, type Result } from "./labels"

// ---------------------------------------------------------------- data
// Liquid colour of each probability gauge (same as the --color-* tokens in index.css)
const GAUGES: { name: ClassName; color: string }[] = [
  { name: "Safe", color: "#16a34a" },
  { name: "Phishing", color: "#ea580c" },
  { name: "Malware domain", color: "#dc2626" },
]

// 5 example inputs (plain text only, never opened)
const EXAMPLES = [
  { label: "google.com", value: "google.com" },
  { label: "amazon.in/deals", value: "https://www.amazon.in/deals" },
  { label: "Fake SBI KYC", value: "sbi-kyc-update.in-verify.xyz/login" },
  { label: "Fake PayPal", value: "http://paypal.com-account-verify.secure-signin.top/webapps/login.php" },
  { label: "DGA domain", value: "xk2j9qpl3vbn.com" },
]

// ---------------------------------------------------------------- small pieces
function Background() {
  // A blue-to-white gradient with three soft, slowly drifting colour blobs
  return (
    <div aria-hidden className="pointer-events-none fixed inset-0 -z-10 overflow-hidden">
      <div className="absolute inset-0 bg-gradient-to-b from-[#2563eb] via-[#93b4fb] via-55% to-white" />
      <div className="blob absolute -left-32 -top-40 size-[34rem] rounded-full bg-[#1e40af]/50 blur-3xl" />
      <div className="blob blob-2 absolute -right-40 top-10 size-[30rem] rounded-full bg-white/60 blur-3xl" />
      <div className="blob blob-3 absolute bottom-[-10rem] left-1/3 size-[36rem] rounded-full bg-sky-200/60 blur-3xl" />
    </div>
  )
}

function RoundButton({ label, onClick, children }: { label: string; onClick: () => void; children: React.ReactNode }) {
  return (
    <button
      type="button"
      onClick={onClick}
      aria-label={label}
      title={label}
      className="grid size-12 place-items-center rounded-full border border-slate-300 bg-slate-50 text-slate-600 transition hover:border-brand hover:bg-blue-50 hover:text-brand focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-brand"
    >
      {children}
    </button>
  )
}

// The link, with the words that looked suspicious highlighted
function HighlightedLink({ result }: { result: Result }) {
  const mark = LABELS[result.label].mark
  const anyMarked = result.parts.some((part) => part.score > 0)
  return (
    <div className="mt-4">
      <p className="break-all rounded-xl bg-slate-50 px-4 py-3 font-mono text-[15px] leading-8 text-slate-700 ring-1 ring-slate-200">
        {result.parts.map((part, i) =>
          part.score > 0 ? (
            <mark
              key={i}
              title="This part made the link look suspicious"
              className={`rounded-md px-1 py-0.5 text-white ${mark}`}
            >
              {part.text}
            </mark>
          ) : (
            <span key={i}>{part.text}</span>
          ),
        )}
      </p>
      {anyMarked && <p className="mt-1.5 text-xs text-slate-500">Highlighted: the parts that made the link look suspicious.</p>}
    </div>
  )
}

function ResultCard({ result }: { result: Result }) {
  const c = LABELS[result.label]
  const Icon = c.icon

  // Start the gauges empty, then fill them so the liquid sloshes up
  const [filled, setFilled] = useState(false)
  useEffect(() => {
    const timer = setTimeout(() => setFilled(true), 150)
    return () => clearTimeout(timer)
  }, [])

  return (
    <motion.section
      key={result.text}
      initial={{ opacity: 0, y: 16 }}
      animate={{ opacity: 1, y: 0 }}
      exit={{ opacity: 0, y: 8 }}
      transition={{ duration: 0.35, ease: "easeOut" }}
      aria-live="polite"
      className="mt-8 rounded-3xl bg-white p-6 shadow-[0_16px_40px_rgba(30,64,175,0.14)] sm:p-7"
    >
      <div className={`inline-flex items-center gap-2 rounded-full px-4 py-1.5 ring-1 ${c.tint}`}>
        <Icon className={`size-5 ${c.color}`} strokeWidth={2.2} />
        <span className={`text-lg font-bold ${c.color}`}>{result.label}</span>
        {result.confidence !== undefined && result.label !== "Not sure" && (
          <span className={`text-sm font-medium ${c.color}`}>· {Math.round(result.confidence * 100)}% confident</span>
        )}
      </div>
      <p className="mt-3 text-slate-600">{c.text}</p>
      {result.reason && <p className="mt-1 text-sm text-slate-500">{result.reason}</p>}

      <HighlightedLink result={result} />

      {/* One sloshing tank per class (CNN+LSTM probabilities), only when the model answered */}
      {result.probabilities && (
        <div className="mt-6 flex flex-wrap justify-center gap-6 sm:gap-10">
          {GAUGES.map((g) => (
            <div key={g.name} className="flex flex-col items-center gap-2">
              <SloshGauge
                value={filled ? Math.round(result.probabilities![g.name] * 100) : 0}
                liquidColor={g.color}
                glassColor="#eef2f7"
                width={96}
                height={170}
                radius={22}
                ariaLabel={`${g.name} probability`}
              />
              <span className="text-sm font-medium text-slate-700">{g.name}</span>
            </div>
          ))}
        </div>
      )}
    </motion.section>
  )
}

// ---------------------------------------------------------------- page
export default function App() {
  const [url, setUrl] = useState("")
  const [result, setResult] = useState<Result | null>(null)
  const [error, setError] = useState("")
  const [loading, setLoading] = useState(false)
  const [view, setView] = useState<"check" | "history">("check")
  const [history, setHistory] = useState<HistoryItem[]>(loadHistory)
  const inputRef = useRef<HTMLTextAreaElement>(null)

  // Show a saved check again (from the History page)
  function openFromHistory(item: HistoryItem) {
    setUrl(item.result.text)
    setResult(item.result)
    setError("")
    setView("check")
  }

  function fill(value: string) {
    setUrl(value)
    setResult(null)
    setError("")
    inputRef.current?.focus()
  }

  async function check() {
    if (!url.trim()) {
      setError("Please paste a URL or domain first.")
      return
    }
    setLoading(true)
    setError("")
    try {
      // Only the text is sent to our own server. The link itself is never opened.
      const response = await fetch("/api/predict", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ url }),
      })
      const data = await response.json()
      if (data.error) setError(data.error)
      else {
        setResult(data)
        setHistory((items) => addToHistory(items, data)) // remember it on the History page
      }
    } catch {
      setError("Can't reach the LinkGuard server. Is python api/server.py running?")
    } finally {
      setLoading(false)
    }
  }

  return (
    <>
      <Background />
      <main className="mx-auto flex min-h-svh max-w-3xl flex-col px-5 pb-12 pt-12 sm:pt-20">
        {/* Title */}
        <header className="text-center text-white">
          <div className="mx-auto mb-5 grid size-14 place-items-center rounded-2xl bg-white/20 ring-1 ring-white/40 backdrop-blur">
            <ShieldCheck className="size-8" strokeWidth={2} />
          </div>
          <h1 className="text-4xl font-bold tracking-tight sm:text-5xl">LinkGuard</h1>
          <p className="mx-auto mt-3 max-w-lg text-base text-white/90 sm:text-lg">
            Spot phishing links and malware domains from the text alone. The link is never opened.
          </p>
        </header>

        {/* Switch between checking a link and the list of links checked before */}
        <nav aria-label="Pages" className="mx-auto mt-8 flex rounded-full bg-white/20 p-1 ring-1 ring-white/40 backdrop-blur">
          {([["check", "Check a link", SearchCheck], ["history", `History (${history.length})`, History]] as const).map(
            ([id, text, Icon]) => (
              <button
                key={id}
                type="button"
                onClick={() => setView(id)}
                aria-current={view === id ? "page" : undefined}
                className={`inline-flex items-center gap-2 rounded-full px-5 py-2 text-sm font-semibold transition ${
                  view === id ? "bg-white text-brand shadow" : "text-white hover:bg-white/15"
                }`}
              >
                <Icon className="size-4" /> {text}
              </button>
            ),
          )}
        </nav>

        {view === "history" ? (
          <HistoryPage
            items={history}
            onOpen={openFromHistory}
            onDelete={(id) => setHistory((items) => removeFromHistory(items, id))}
            onClear={() => setHistory(clearHistory())}
          />
        ) : (
          <>
          {/* Prompt card */}
          <form
            onSubmit={(e) => {
              e.preventDefault()
              check()
            }}
            className="mt-10 rounded-[2rem] bg-white p-5 shadow-[0_0_0_8px_rgba(255,255,255,0.35),0_24px_60px_rgba(30,64,175,0.25)] sm:p-6"
          >
            <label htmlFor="url" className="sr-only">
              Paste a URL or domain
            </label>
            <textarea
              id="url"
              ref={inputRef}
              value={url}
              onChange={(e) => setUrl(e.target.value)}
              onKeyDown={(e) => {
                // Enter checks the link, Shift+Enter adds a new line
                if (e.key === "Enter" && !e.shiftKey) {
                  e.preventDefault()
                  check()
                }
              }}
              rows={3}
              placeholder="Paste a URL or domain…"
              spellCheck={false}
              className="w-full resize-none bg-transparent text-lg text-slate-900 outline-none placeholder:text-slate-500"
            />
            <div className="mt-3 flex items-center gap-3">
              <RoundButton
                label="Try a random example"
                onClick={() => fill(EXAMPLES[Math.floor(Math.random() * EXAMPLES.length)].value)}
              >
                <Sparkles className="size-5" />
              </RoundButton>
              <RoundButton label="Clear" onClick={() => fill("")}>
                <X className="size-5" />
              </RoundButton>
              <button
                type="submit"
                disabled={loading}
                className="ml-auto inline-flex h-13 items-center gap-2 rounded-full bg-brand px-7 font-semibold text-white shadow-[0_8px_20px_rgba(37,99,235,0.35)] transition hover:bg-brand-dark focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-brand disabled:opacity-70"
              >
                {loading ? <Loader2 className="size-5 animate-spin" /> : <SendHorizontal className="size-5" />}
                Check
              </button>
            </div>
          </form>

          {/* Example chips */}
          <p className="mt-6 text-center text-sm font-medium text-slate-700">Try an example</p>
          <div className="mt-3 flex flex-wrap justify-center gap-2">
            {EXAMPLES.map((ex) => (
              <button
                key={ex.label}
                type="button"
                onClick={() => fill(ex.value)}
                className="rounded-full border border-blue-200 bg-white/75 px-4 py-2 text-sm text-blue-900 backdrop-blur transition hover:border-brand hover:bg-white hover:text-brand"
              >
                {ex.label}
              </button>
            ))}
          </div>

          {/* Result or error */}
          <AnimatePresence mode="wait">
            {error && (
              <motion.p
                key="error"
                initial={{ opacity: 0 }}
                animate={{ opacity: 1 }}
                exit={{ opacity: 0 }}
                role="alert"
                className="mt-8 rounded-2xl bg-amber-50 px-5 py-3 text-amber-800 ring-1 ring-amber-200"
              >
                {error}
              </motion.p>
            )}
            {!error && result && <ResultCard key={result.text} result={result} />}
          </AnimatePresence>
          </>
        )}

        <footer className="mt-auto pt-12 text-center text-sm text-slate-500">
          Safety checks (trusted websites, look-alikes, IP addresses, shorteners…), then a CNN + LSTM model with a CNN as a second opinion · reads the link text only · it can make mistakes, so stay careful with links you don’t trust
        </footer>
      </main>
    </>
  )
}
