import { Bug, ShieldAlert, ShieldCheck, ShieldQuestion } from "lucide-react"

// Shared by the Check page (App.tsx) and the History page (HistoryPage.tsx)
export type ClassName = "Safe" | "Phishing" | "Malware domain"
export type Label = ClassName | "Not sure"

export type Result = {
  text: string
  label: Label
  // Who answered: the trusted-website list, a look-alike check, another rule, or the model
  source: "trusted" | "lookalike" | "rule" | "model"
  reason: string // why: trusted website, look-alike, or why the model is "Not sure"
  confidence?: number // only when the model answered
  probabilities?: Record<ClassName, number> // only when the model answered
  parts: { text: string; score: number }[] // the link split into words; score > 0 = looked suspicious
}

// How each answer looks in the result card
export const LABELS: Record<Label, { color: string; tint: string; mark: string; icon: typeof ShieldCheck; text: string }> = {
  Safe: {
    color: "text-safe",
    tint: "bg-green-50 ring-green-200",
    mark: "bg-safe",
    icon: ShieldCheck,
    text: "This looks like a normal website.",
  },
  Phishing: {
    color: "text-phishing",
    tint: "bg-orange-50 ring-orange-200",
    mark: "bg-phishing",
    icon: ShieldAlert,
    text: "This looks like a fake page built to steal passwords or OTPs.",
  },
  "Malware domain": {
    color: "text-malware",
    tint: "bg-red-50 ring-red-200",
    mark: "bg-malware",
    icon: Bug,
    text: "This looks like a machine-made name an infected computer uses to call its attacker.",
  },
  "Not sure": {
    color: "text-unsure",
    tint: "bg-amber-50 ring-amber-200",
    mark: "bg-unsure",
    icon: ShieldQuestion,
    text: "LinkGuard can't tell from the text alone. It isn't calling this phishing, but check it yourself before typing any details.",
  },
}

