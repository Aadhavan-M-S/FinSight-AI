import type { Citation } from './api'

export type AgentAnswer = {
  answer: string
  citations: Citation[]
  agent: { mode: 'local' | 'groq'; steps: string[]; notice: string | null }
}

export function AgentReview({ result, cite }: { result: AgentAnswer; cite?: (source: Citation) => void }) {
  return <>
    <p className="agent-answer">{result.answer}</p>
    {cite && result.citations.length > 0 && <div className="actions flex-wrap">
      {result.citations.map(source => <button type="button" className="link" key={source.id} onClick={() => cite(source)}>
        {source.document_name} · p. {source.page} ↗
      </button>)}
    </div>}
    <details>
      <summary>{result.agent.mode === 'groq' ? 'Agent tool activity' : 'Local tool activity'}</summary>
      {result.agent.notice && <p>{result.agent.notice}</p>}
      <ul>{result.agent.steps.map((step, index) => <li key={index}>{step}</li>)}</ul>
    </details>
  </>
}
