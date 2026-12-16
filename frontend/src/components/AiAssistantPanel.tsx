import { useState } from 'react'
import { useDeals } from '../deals/DealContext'
import { useMutation } from '../hooks/useAsync'
import { api } from '../lib/api'
import { Badge, Button, ErrorBanner, NoticeBar, ProvenanceChip } from './ui'

interface Citation {
  source_id: string
  source_type: string
  label: string
  provenance: string
}

interface AiResponse {
  deal_id: string
  question: string
  provider: string
  answer: string
  citations: Citation[]
  value_kind: 'ai_commentary'
  disclaimer: string
}

const SAMPLE_QUESTIONS = [
  'What is driving EPS accretion or dilution?',
  'What are the main financial quality red flags?',
  'What synergies are modelled and what is breakeven?',
  'What are the key valuation and LBO metrics?',
]

export function AiAssistantDrawer({ open, onClose }: { open: boolean; onClose: () => void }) {
  const { current } = useDeals()
  const [question, setQuestion] = useState('')
  const [history, setHistory] = useState<AiResponse[]>([])

  const ask = useMutation(async (q: string) => {
    if (!current) throw new Error('Select a deal first.')
    const res = await api.post<AiResponse>('/api/v1/ai/query', {
      deal_id: current.id,
      question: q,
    })
    setHistory((prev) => [res, ...prev])
    setQuestion('')
    return res
  })

  if (!open) return null

  return (
    <aside className="flex w-96 shrink-0 flex-col border-l border-ink-700 bg-ink-900">
      <div className="flex items-center justify-between border-b border-ink-700 px-4 py-3">
        <div>
          <div className="flex items-center gap-2">
            <h2 className="text-[13px] font-semibold text-ink-50">AI Research Assistant</h2>
            <ProvenanceChip kind="ai_commentary" />
          </div>
          <p className="text-[10.5px] text-ink-500">
            {current ? `Grounded in ${current.name}` : 'Select a deal to query'}
          </p>
        </div>
        <Button size="sm" variant="ghost" onClick={onClose}>
          Close
        </Button>
      </div>

      <div className="border-b border-ink-700 p-3 space-y-2">
        <textarea
          rows={3}
          value={question}
          onChange={(e) => setQuestion(e.target.value)}
          placeholder="Ask about filings, accretion/dilution, red flags, synergies, or valuation…"
          className="w-full rounded border border-ink-600 bg-ink-950 px-2.5 py-1.5 text-[12px] text-ink-100 placeholder:text-ink-500 focus:border-accent-500 focus:outline-none"
        />
        <div className="flex items-center justify-between gap-2">
          <Button
            size="sm"
            variant="primary"
            disabled={!current || ask.pending || question.trim().length < 2}
            onClick={() => void ask.run(question.trim())}
          >
            {ask.pending ? 'Retrieving…' : 'Ask with evidence'}
          </Button>
          <span className="text-[10px] text-ink-500">Read-only · cites sources</span>
        </div>
        <div className="flex flex-wrap gap-1 pt-1">
          {SAMPLE_QUESTIONS.map((sq) => (
            <button
              key={sq}
              type="button"
              disabled={!current || ask.pending}
              onClick={() => void ask.run(sq)}
              className="rounded border border-ink-700 bg-ink-850 px-2 py-0.5 text-[10px] text-ink-300 hover:border-accent-500/60 hover:text-ink-100 disabled:opacity-50"
            >
              {sq}
            </button>
          ))}
        </div>
        {ask.error && <ErrorBanner message={ask.error} />}
      </div>

      <div className="flex-1 space-y-3 overflow-y-auto p-3">
        {history.length === 0 ? (
          <NoticeBar>
            Answers retrieve stored SEC facts, model outputs, assumptions and red flags before responding. No
            calculations are performed by an LLM.
          </NoticeBar>
        ) : (
          history.map((item, idx) => (
            <div key={idx} className="space-y-2 rounded border border-ink-700 bg-ink-850 p-3">
              <div className="flex items-center justify-between gap-2">
                <span className="text-[11.5px] font-medium text-accent-300">{item.question}</span>
                <Badge tone="neutral">{item.provider}</Badge>
              </div>
              <pre className="whitespace-pre-wrap font-sans text-[11.5px] leading-relaxed text-ink-200">
                {item.answer}
              </pre>
              {item.citations.length > 0 && (
                <div className="border-t border-ink-700/70 pt-2">
                  <div className="mb-1 text-[10px] font-semibold uppercase tracking-wider text-ink-500">
                    Retrieved citations ({item.citations.length})
                  </div>
                  <ul className="space-y-1">
                    {item.citations.map((c) => (
                      <li key={c.source_id} className="text-[10.5px] text-ink-400">
                        <code className="text-teal-400">{c.source_id}</code> — {c.label}
                      </li>
                    ))}
                  </ul>
                </div>
              )}
            </div>
          ))
        )}
      </div>
    </aside>
  )
}
