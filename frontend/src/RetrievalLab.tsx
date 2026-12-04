import { useCallback, useEffect, useState, type FormEvent } from 'react'
import { api, apiRoot, json } from './api'
import { AgentReview, type AgentAnswer } from './AgentReview'
import { running, score, type Dataset, type Finding, type Page, type Run } from './benchmarks'
import './benchmark.css'

type RankedPage = { id: string; page: number | null; document: string; excerpt: string }
type Rankings = { baseline: RankedPage[]; variant: RankedPage[] }
type ReviewState = { busy?: boolean; result?: AgentAnswer; error?: string }
const LAB_RUNS = '/evaluations?task=retrieval_lab'
const PAGE_SIZE = 10
const names: Record<string, string> = { windows: 'BM25 with shorter passages', hybrid: 'Hybrid with reranking' }
const items = [
  ['recall', 'Recall'],
  ['precision', 'Precision'],
  ['mrr', 'MRR'],
  ['ndcg', 'nDCG'],
] as const

export default function RetrievalLab({ goBenchmarks }: { goBenchmarks: () => void }) {
  const [dataset, setDataset] = useState<Dataset>()
  const [runs, setRuns] = useState<Run[]>([])
  const [selected, setSelected] = useState('')
  const [variant, setVariant] = useState('windows')
  const [limit, setLimit] = useState(5)
  const [topK, setTopK] = useState(5)
  const [error, setError] = useState('')
  const [busy, setBusy] = useState(false)
  const [loading, setLoading] = useState(true)
  const [reviewTarget, setReviewTarget] = useState('')
  const [reviews, setReviews] = useState<Record<string, ReviewState>>({})
  const installed = dataset?.installations.some(item => item.split === 'open_source')
  const selectedRun = runs.find(run => run.id === selected) ?? runs[0]
  const selectedReview = selectedRun ? reviews[selectedRun.id] : undefined
  const active = runs.some(run => running(run.state))

  const refresh = useCallback(async () => {
    try {
      const [bench, history] = await Promise.all([api<Dataset>('/benchmarks/financebench'), api<Run[]>(LAB_RUNS)])
      setDataset(bench); setRuns(history)
    } catch (err) { setError((err as Error).message) } finally { setLoading(false) }
  }, [])
  useEffect(() => { void refresh() }, [refresh])
  useEffect(() => {
    if (!active) return
    const timer = setInterval(() => void refresh(), 1300)
    return () => clearInterval(timer)
  }, [active, refresh])

  const requestReview = useCallback(async (id: string) => {
    setReviews(current => ({ ...current, [id]: { busy: true } }))
    try {
      const result = await api<AgentAnswer>('/evaluations/' + id + '/agent-review', { method: 'POST' })
      setReviews(current => ({ ...current, [id]: { result } }))
    } catch (err) {
      setReviews(current => ({ ...current, [id]: { error: (err as Error).message } }))
    }
  }, [])
  useEffect(() => {
    const run = runs.find(item => item.id === reviewTarget)
    if (!run || running(run.state)) return
    setReviewTarget('')
    void requestReview(run.id)
  }, [runs, reviewTarget, requestReview])

  async function start(event: FormEvent) {
    event.preventDefault(); setBusy(true); setError('')
    try {
      const result = await api<Run>('/evaluations/lab', json('POST', { variant, limit, top_k: topK }))
      setRuns(current => [result, ...current.filter(run => run.id !== result.id)])
      setSelected(result.id)
      setReviewTarget(result.id)
      await refresh()
    } catch (err) { setError((err as Error).message) } finally { setBusy(false) }
  }

  return <>
    <section className="panel benchmark">
      <h2>Compare retrieval on the same questions</h2>
      <p>Both methods rank pages from the same designated FinanceBench filing. Relevance labels are used for scoring after ranking.</p>
      {loading && <p role="status" className="notice">Checking installed benchmark data…</p>}
      {!loading && !installed && <div className="notice">
        <p>Install the FinanceBench public split in Benchmark Library to run a comparison.</p>
        <button className="link" onClick={goBenchmarks}>Open Benchmark Library ↗</button>
      </div>}
      <form className="form-row" onSubmit={start}>
        <label>Baseline<input value="Whole-page BM25" readOnly/></label>
        <label>Compare against<select value={variant} onChange={event => setVariant(event.target.value)}>
          {Object.entries(names).map(([key, label]) => <option key={key} value={key}>{label}</option>)}
        </select></label>
        <label>Questions<input type="number" min={1} max={30} required value={limit} onChange={event => setLimit(Number(event.target.value))}/></label>
        <label>Top K<input type="number" min={1} max={20} required value={topK} onChange={event => setTopK(Number(event.target.value))}/></label>
        <button className="primary" disabled={!installed || busy || active}>{busy ? 'Starting…' : 'Run comparison'}</button>
      </form>
      <small>Uses the first eligible publisher questions. Hybrid loads the configured embedding and reranking models.</small>
      {error && <p className="notice error" role="alert">{error}</p>}
    </section>
    {!!runs.length && <section className="panel benchmark">
      <label>Saved comparisons<select value={selectedRun?.id ?? ''} onChange={event => setSelected(event.target.value)}>
        {runs.map(run => <option key={run.id} value={run.id}>
          {new Date(run.started_at).toLocaleString()} · {names[String(run.config.variant)]} · {run.state}
        </option>)}
      </select></label>
      {selectedRun && <LabResult key={selectedRun.id} run={selectedRun} refresh={refresh}/>}
      {selectedRun && !running(selectedRun.state) && <section className="benchmark-record">
        <h3>Retrieval review</h3>
        {selectedReview?.result ? <AgentReview result={selectedReview.result}/> :
          <button className="outline" disabled={selectedReview?.busy || reviewTarget === selectedRun.id}
            onClick={() => void requestReview(selectedRun.id)}>
            {selectedReview?.busy ? 'Reviewing scores…' : 'Review with agent'}
          </button>}
        {selectedReview?.error && <p className="notice error" role="alert">{selectedReview.error}</p>}
      </section>}
    </section>}
  </>
}

function LabResult({ run, refresh }: { run: Run; refresh: () => Promise<void> }) {
  const [results, setResults] = useState<Page<Finding>>()
  const [error, setError] = useState('')
  const [offset, setOffset] = useState(0)
  const [cancelBusy, setCancelBusy] = useState(false)
  const active = running(run.state)
  const path = '/evaluations/' + run.id
  const k = Number(run.config.top_k)
  useEffect(() => {
    let current = true
    api<Page<Finding>>(path + '/results?' + new URLSearchParams({ limit: String(PAGE_SIZE), offset: String(offset) }))
      .then(data => { if (current) setResults(data) })
      .catch(err => { if (current) setError(err.message) })
    return () => { current = false }
  }, [path, offset, run.attempted, run.state])

  async function cancel() {
    setCancelBusy(true); setError('')
    try { await api(path + '/cancel', { method: 'POST' }); await refresh() }
    catch (err) { setError((err as Error).message) } finally { setCancelBusy(false) }
  }

  const namesKey = names[String(run.config.variant)]
  return <>
    <div className="panel-heading"><h2>Comparison results</h2><span className={'pill ' + (run.state === 'completed' ? 'completed' : '')}>{run.state}</span></div>
    <div className="benchmark-counts">
      <span><b>{run.attempted}/{run.target}</b> attempted</span>
      <span><b>{run.completed}</b> scored</span><span><b>{run.failed}</b> failed</span>
      <span><b>{run.unscored}</b> unscored</span>
    </div>
    {active && <progress value={run.attempted} max={run.target}/>}
    {(error || run.error) && <p className="notice error" role="alert">{error || run.error}</p>}
    {!!run.completed && <div className="table-wrap"><table>
      <thead><tr><th>Metric</th><th>Whole-page BM25</th><th>{namesKey}</th><th>Change (percentage points)</th><th>Questions</th></tr></thead>
      <tbody>{items.map(([metric, label]) => {
        const key = metric + '@' + k
        const first = run.metrics['baseline_' + key]
        const second = run.metrics['variant_' + key]
        if (first == null || second == null) return null
        const delta = (second - first) * 100
        return <tr key={key}><td>{label}@{k}</td><td>{score(first)}</td><td>{score(second)}</td>
          <td>{delta > 0 ? '+' : ''}{delta.toFixed(2)}</td><td>{run.metric_counts['baseline_' + key]}</td></tr>
      })}</tbody>
    </table></div>}
    {run.metrics.baseline_ms != null && run.metrics.variant_ms != null && <small>
      Mean ranking time {run.metrics.baseline_ms.toFixed(1)} ms (baseline) and {run.metrics.variant_ms.toFixed(1)} ms (variant)
    </small>}
    <div className="actions">
      {active ? <button className="outline" disabled={cancelBusy || !!run.cancel_requested} onClick={() => void cancel()}>
        {run.cancel_requested ? 'Cancelling…' : 'Cancel comparison'}</button> :
        <><a className="outline" href={apiRoot + path + '/export?format=json'}>Export JSON</a>
          <a className="outline" href={apiRoot + path + '/export?format=csv'}>Export CSV</a></>}
    </div>
    {results?.items.map(row => {
      const rankings = row.prediction as Rankings | null
      return <details className="benchmark-record" key={row.question_id}>
        <summary>{row.question} <span className="pill">{row.state}</span></summary>
        {row.error && <p className="notice error">{row.error}</p>}
        {rankings && <div className="overview-grid">
          {([['Whole-page BM25', rankings.baseline], [namesKey, rankings.variant]] as const).map(([name, pages]) =>
            <div key={name}><h3>{name}</h3>{pages.map((page, i) =>
              <article className="benchmark-excerpt" key={page.id}>
                <b>Rank {i + 1} · {page.document} · page {page.page}
                  {row.relevant_ids.includes(page.id) ? ' · relevant' : ''}
                </b><p>{page.excerpt}</p>
              </article>)}</div>)}
        </div>}
      </details>
    })}
    {results && results.total > PAGE_SIZE && <div className="benchmark-pages">
      <span>{offset + 1}–{Math.min(offset + PAGE_SIZE, results.total)} of {results.total}</span>
      <div className="actions"><button className="outline" disabled={!offset} onClick={() => setOffset(offset - PAGE_SIZE)}>Previous</button>
        <button className="outline" disabled={offset + PAGE_SIZE >= results.total} onClick={() => setOffset(offset + PAGE_SIZE)}>Next</button></div>
    </div>}
  </>
}
