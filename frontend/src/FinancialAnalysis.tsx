import { useState, type FormEvent } from 'react'
import { Bar, BarChart, CartesianGrid, Cell, ResponsiveContainer, Tooltip, XAxis, YAxis } from 'recharts'
import { api, json, type Citation, type Report } from './api'
import { AgentReview, type AgentAnswer } from './AgentReview'
import './benchmark.css'

export type AnalysisPage = 'statement-checks' | 'revenue-drivers' | 'filing-changes'

type Figure = { label: string; value: string; currency: string; year: number; citation: Citation }
type Check = {
  title: string; year: number; status: 'balanced' | 'difference' | 'insufficient'; formula: string
  computed?: string; reported?: string; gap?: string; tolerance?: string; currency?: string
  inputs?: Figure[]; reason?: string
}
type Bridge = {
  earlier_year: number; later_year: number; currency: string; change: string; reconciliation_gap: string
  disclosure: Citation; totals: Figure[]; rows: {
    category: string; earlier: Figure; later: Figure; change: string; share: string | null
  }[]
}
type Change = { status: string; before: Citation | null; after: Citation | null; moved: boolean }
type ChangeList = {
  earlier_year: number; later_year: number; counts: Record<string, number>; changes: Change[]
}
type Params = Record<string, string | number | null>
type Payload = { checks: Check[]; review: AgentAnswer } | Bridge | ChangeList
type OpenCitation = (citation: Citation) => void

export function numberLabel(value: string, currency = '') {
  const [integer, decimals] = value.split('.')
  const number = integer.replace(/\B(?=(\d{3})+(?!\d))/g, ',') + (decimals ? '.' + decimals : '')
  return currency ? number + ' ' + currency : number
}

function Source({ item, cite, text }: { item: Citation; cite: OpenCitation; text?: string }) {
  return <button type="button" className="link" onClick={() => cite(item)}>
    {text ?? item.document_name} · p. {item.page} ↗
  </button>
}

function ReportSelect({ reports, value, onChange, name }: {
  reports: Report[]; value: string; onChange: (report: Report | undefined) => void; name: string
}) {
  return <label>{name}<select required value={value} onChange={event => onChange(reports.find(report => report.id === event.target.value))}>
    <option value="">Choose an indexed filing</option>
    {reports.map(report => <option key={report.id} value={report.id}>
      {report.company_name ?? report.filename}{report.year ? ' · FY' + report.year : ''} · {report.filename}
    </option>)}
  </select></label>
}

export default function FinancialAnalysis({ page, reports, cite, goLibrary }: {
  page: AnalysisPage; reports: Report[]; cite: OpenCitation; goLibrary: () => void
}) {
  const ready = reports.filter(report => report.status === 'completed')
  const [documentId, setDocumentId] = useState('')
  const [earlierId, setEarlierId] = useState('')
  const [start, setStart] = useState('')
  const [end, setEnd] = useState('')
  const [result, setResult] = useState<{ data: Payload; params: Params }>()
  const [failure, setFailure] = useState('')
  const [busy, setBusy] = useState(false)
  const isFiling = page === 'filing-changes'
  const isBridge = page === 'revenue-drivers'
  const report = ready.find(item => item.id === documentId)
  const priorReports = report && isFiling ? ready.filter(item => item.company_id === report.company_id &&
    item.id !== report.id && (item.year == null || report.year == null || item.year < report.year)) : ready
  const reset = () => { setResult(undefined); setFailure('') }
  function choose(next: Report | undefined) {
    setDocumentId(next?.id ?? '')
    setEarlierId('')
    setEnd(next?.year ? String(next.year) : '')
    setStart(next?.year ? String(next.year - 1) : '')
    reset()
  }
  async function run(event: FormEvent) {
    event.preventDefault()
    reset(); setBusy(true)
    const params: Params = isFiling ? { earlier_id: earlierId, later_id: documentId }
      : isBridge ? { document_id: documentId, earlier_year: Number(start), later_year: Number(end) }
      : { document_id: documentId, year: end ? Number(end) : null }
    try {
      const data = await api<Payload>('/analysis/' + page, json('POST', params))
      setResult({ data, params })
    } catch (err) { setFailure((err as Error).message) } finally { setBusy(false) }
  }
  if (!ready.length) return <section className="panel">
    <h2>Upload an indexed filing to get started</h2>
    <p className="notice">This analysis uses the facts and text extracted from your PDFs.</p>
    <button className="primary" type="button" onClick={goLibrary}>Open document library</button>
  </section>
  return <>
    <form className="form-row panel" onSubmit={run}>
      <fieldset className="form-row w-full min-w-0" disabled={busy}>
        <ReportSelect reports={ready} value={documentId} onChange={choose} name={isFiling ? 'Later filing' : 'Filing'}/>
        {isFiling ? <ReportSelect reports={priorReports} value={earlierId} name="Earlier filing"
          onChange={item => { setEarlierId(item?.id ?? ''); reset() }}/>
          : <>
            {isBridge && <label>Earlier fiscal year<input type="number" value={start} required min="1900" max="2200"
              onChange={event => { setStart(event.target.value); reset() }}/></label>}
            <label>{isBridge ? 'Later fiscal year' : 'Fiscal year'}<input type="number" value={end} required={isBridge}
              min="1900" max="2200" placeholder="Report year" onChange={event => { setEnd(event.target.value); reset() }}/></label>
          </>}
        <button className="primary" disabled={!documentId || (isFiling && !earlierId) || busy}>
          {busy ? 'Analyzing…' : isFiling ? 'Compare risk factors' : isBridge ? 'Calculate drivers' : 'Run statement checks'}
        </button>
      </fieldset>
    </form>
    {failure && <p className="notice error" role="alert">{failure}</p>}
    {result && 'checks' in result.data && <>
      <Checks checks={result.data.checks} cite={cite}/>
      <section className="panel benchmark">
        <h2>Statement check review</h2>
        <AgentReview result={result.data.review} cite={cite}/>
      </section>
    </>}
    {result && 'rows' in result.data && <>
      <RevenueResult bridge={result.data} cite={cite}/>
      <Questions endpoint={page} params={result.params} cite={cite}
        examples={['Which category contributed most?', 'Which categories declined?', 'What was the overall change?']}/>
    </>}
    {result && 'changes' in result.data && <>
      <Changes result={result.data} cite={cite}/>
      <Questions endpoint={page} params={result.params} cite={cite}
        examples={['What changed in supply chain risk?', 'What changed about inflation?']}/>
    </>}
  </>
}

function Checks({ checks, cite }: { checks: Check[]; cite: OpenCitation }) {
  return <div className="overview-grid">{checks.map(check => <section className="panel benchmark" key={check.title}>
    <div className="panel-heading">
      <h2>{check.title}</h2><span className={'pill ' + (check.status === 'balanced' ? 'completed' : '')}>
        {check.status === 'balanced' ? 'Balanced' : check.status === 'difference' ? 'Review difference' : 'Insufficient evidence'}
      </span>
    </div>
    <small>FY{check.year} · {check.formula}</small>
    {check.reason ? <p className="notice">{check.reason}</p> : <>
      <p><b>Difference {numberLabel(check.gap ?? '', check.currency)}</b></p>
      <p>Calculated {numberLabel(check.computed ?? '', check.currency)} · Reported {numberLabel(check.reported ?? '', check.currency)}</p>
      <small>Rounding tolerance {numberLabel(check.tolerance ?? '', check.currency)}</small>
      <div className="table-wrap"><table><thead><tr><th>Input</th><th>Reported value</th><th>Evidence</th></tr></thead>
        <tbody>{check.inputs?.map(item => <tr key={item.citation.id}>
          <td>{item.label}</td><td>{numberLabel(item.value, item.currency)}</td><td><Source item={item.citation} cite={cite} text="PDF"/></td>
        </tr>)}</tbody></table></div>
    </>}
  </section>)}</div>
}

const compact = new Intl.NumberFormat(undefined, { notation: 'compact', maximumFractionDigits: 2 })

function RevenueResult({ bridge, cite }: { bridge: Bridge; cite: OpenCitation }) {
  let running = 0
  const chart = bridge.rows.map(row => {
    const start = running
    const delta = Number(row.change)
    running += delta
    return { name: row.category, delta, span: [Math.min(start, running), Math.max(start, running)] }
  })
  const net = Number(bridge.change)
  chart.push({ name: 'Reported change', delta: net, span: [Math.min(0, net), Math.max(0, net)] })
  return <section className="panel benchmark">
    <div className="panel-heading"><h2>Revenue drivers</h2><Source item={bridge.disclosure} cite={cite} text="Product disclosure"/></div>
    <p><b>Net change {numberLabel(bridge.change, bridge.currency)}</b> · FY{bridge.earlier_year} to FY{bridge.later_year}</p>
    <p>Difference between reported and attributed change {numberLabel(bridge.reconciliation_gap, bridge.currency)}</p>
    <div className="actions">{bridge.totals.map(total =>
      <Source item={total.citation} key={total.year} cite={cite} text={'FY' + total.year + ' reported total'}/>)}</div>
    <div className="chart" aria-label="Contributions to the reported revenue change">
      <ResponsiveContainer width="100%" height={260}>
        <BarChart data={chart} margin={{ bottom: 16 }}>
          <CartesianGrid vertical={false} stroke="#e4eae0"/>
          <XAxis dataKey="name" tick={{ fontSize: 11 }} tickFormatter={name => name.length > 14 ? name.slice(0, 13) + '…' : name}/>
          <YAxis width={72} tickFormatter={value => compact.format(value)} tick={{ fontSize: 11 }}/>
          <Tooltip content={({ active, payload }) => {
            const point = payload?.[0]?.payload as typeof chart[number] | undefined
            return active && point ? <div className="panel"><b>{point.name}</b><p>{numberLabel(String(point.delta), bridge.currency)}</p></div> : null
          }}/>
          <Bar dataKey="span">{chart.map((point, i) =>
            <Cell key={point.name} fill={i === chart.length - 1 ? '#284842' : point.delta >= 0 ? '#397e60' : '#a95640'}/>)}
          </Bar>
        </BarChart>
      </ResponsiveContainer>
    </div>
    <div className="table-wrap"><table><thead><tr><th>Category</th><th>FY{bridge.earlier_year}</th><th>FY{bridge.later_year}</th>
      <th>Change ({bridge.currency})</th><th>Share of net change</th></tr></thead>
      <tbody>{bridge.rows.map(row => <tr key={row.category}>
        <td>{row.category}</td>
        <td><Source item={row.earlier.citation} cite={cite} text={numberLabel(row.earlier.value)}/></td>
        <td><Source item={row.later.citation} cite={cite} text={numberLabel(row.later.value)}/></td>
        <td>{numberLabel(row.change)}</td><td>{row.share === null ? 'N/A' : row.share + '%'}</td>
      </tr>)}</tbody>
    </table></div>
  </section>
}

function Changes({ result, cite }: { result: ChangeList; cite: OpenCitation }) {
  const [filter, setFilter] = useState('')
  const [visible, setVisible] = useState(12)
  const filtered = result.changes.filter(change => !filter || change.status === filter)
  return <section className="panel benchmark">
    <div className="panel-heading"><h2>Risk-factor changes</h2><small>FY{result.earlier_year} to FY{result.later_year} · Item 1A</small></div>
    <p>Paragraph matches use text similarity and relative order. Review the two source passages before interpreting importance.</p>
    <div className="benchmark-counts">
      {Object.entries(result.counts).map(([key, count]) => <span key={key}><b>{count}</b> {key}</span>)}
    </div>
    <label>Change type<select value={filter} onChange={event => { setFilter(event.target.value); setVisible(12) }}>
      <option value="">All changes</option>
      {['added', 'removed', 'revised', 'moved'].map(kind => <option key={kind} value={kind}>{kind}</option>)}
    </select></label>
    {!filtered.length && <p className="notice">No changes in this view.</p>}
    {filtered.slice(0, visible).map(item => <article className="benchmark-record" key={(item.after ?? item.before)?.id}>
      <div><span className="pill">{item.status}{item.status === 'revised' && item.moved ? ' and moved' : ''}</span></div>
      <div className="overview-grid">
        {([[item.before, result.earlier_year], [item.after, result.later_year]] as const).map(([source, year]) =>
          <div key={year}><h4>FY{year}</h4>
            {source ? <><p>{source.text}</p><Source item={source} cite={cite}/></> : <p>Unmatched passage</p>}
          </div>)}
      </div>
    </article>)}
    {visible < filtered.length && <button className="outline" onClick={() => setVisible(visible + 12)}>
      Show more ({filtered.length - visible} remaining)
    </button>}
  </section>
}

function Questions({ endpoint, params, cite, examples }: {
  endpoint: AnalysisPage; params: Params; cite: OpenCitation; examples: string[]
}) {
  const [question, setQuestion] = useState('')
  const [answers, setAnswers] = useState<(AgentAnswer & { question: string })[]>([])
  const [busy, setBusy] = useState(false)
  const [failure, setFailure] = useState('')
  async function ask(event: FormEvent) {
    event.preventDefault()
    if (!question.trim()) return
    setBusy(true); setFailure('')
    try {
      const response = await api<AgentAnswer>('/analysis/' + endpoint + '/ask', json('POST', { ...params, question }))
      setAnswers(current => [...current, { ...response, question }])
      setQuestion('')
    } catch (err) { setFailure((err as Error).message) } finally { setBusy(false) }
  }
  return <section className="panel benchmark">
    <h2>Ask the agent about these results</h2>
    <div className="actions flex-wrap">{examples.map(example =>
      <button type="button" className="outline" key={example} disabled={busy} onClick={() => setQuestion(example)}>{example}</button>)}</div>
    <div aria-live="polite">{answers.map((answer, index) => <article className="message" key={index}>
      <b>{answer.question}</b><AgentReview result={answer} cite={cite}/>
    </article>)}</div>
    <form className="form-row" onSubmit={ask}>
      <label>Question<input value={question} maxLength={500} disabled={busy} onChange={event => setQuestion(event.target.value)}/></label>
      <button className="primary" disabled={busy || !question.trim()}>{busy ? 'Finding evidence…' : 'Ask'}</button>
    </form>
    {failure && <p className="notice error" role="alert">{failure}</p>}
  </section>
}
