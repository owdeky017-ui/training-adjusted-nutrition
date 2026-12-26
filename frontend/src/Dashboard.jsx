import React, { useEffect, useRef, useState } from 'react'
import Chart from 'chart.js/auto'
import { request, signOut } from './api'
import { FoodForm, TrainingForm, Transfers } from './Entries'
import dashboardCss from '../../static/index.css?inline'
import './extras.css'

const nutrients = [
  ['energy', 'Energy', 'kcal'],
  ['protein', 'Protein', 'g'],
  ['carb', 'Carbohydrate', 'g'],
]

function Trend({ series }) {
  const [metric, setMetric] = useState('protein')
  const canvas = useRef()
  useEffect(() => {
    const values = key => series.map(row => row[metric + '_' + key])
    const flagged = row => metric === 'protein' && row.false_green
    const unit = metric === 'energy' ? 'kcal' : 'g'
    const chart = new Chart(canvas.current, {
      type: 'line',
      data: {
        labels: series.map(row => row.date.slice(5)),
        datasets: [
          { label: 'Actual (' + unit + ')', data: values('intake'), borderColor: '#2563eb', tension: .25,
            pointRadius: series.map(d => flagged(d) ? 5 : 3),
            pointBackgroundColor: series.map(d => flagged(d) ? '#b91c1c' : '#2563eb') },
          { label: 'Dynamic target', data: values('dynamic'), borderColor: '#15803d', pointRadius: 2 },
          { label: 'Fixed target', data: values('fixed'), borderColor: '#94a3b8', borderDash: [6, 5], pointRadius: 0 },
        ],
      },
      options: { animation:false, maintainAspectRatio:false, interaction:{mode:'index', intersect:false} },
    })
    return () => chart.destroy()
  }, [series, metric])
  return <section className="card trend">
    <div className="chart-head">
      <h2>28-Day Trend · Intake and targets</h2>
      <div className="controls">{nutrients.map(([key,label]) =>
        <button key={key} className="btn" aria-pressed={metric===key} onClick={() => setMetric(key)}>{label}</button>)}</div>
    </div>
    <div className="chart-box"><canvas ref={canvas} aria-label={metric + ' trend'} role="img"/></div>
  </section>
}

function Targets({ today }) {
  const load = today.load
  return <>
    {today.incomplete_food_count > 0 && <p className="notice" role="status">{today.incomplete_food_count} incomplete food entries. Totals are provisional.</p>}
    {today.false_green && <p className="notice">Protein is {today.fixed_deviation.protein_g.status} against the fixed target
      {' '}but {today.deviation.protein_g.remaining} g below the dynamic target.</p>}
    <div className="grid-4">
      <section className="card"><h2>Training Load (session-RPE)</h2>
        <div className="big">{load.ratio == null ? 'No baseline' : load.ratio + '×'}</div>
        <span className="badge b-blue">{load.phase}</span>
        <p className="meta">Acute {load.acute} · Chronic {load.chronic}</p>
      </section>
      {nutrients.map(([metric,label,unit]) => {
        const key = metric + '_' + unit
        const d = today.deviation[key]
        return <section className="card" key={key}>
          <h2>{label} ({unit})</h2><div className="big">{d.intake} / {d.target} {unit}</div>
          <span className={'badge ' + (d.status === 'on target' ? 'b-green' : d.status === 'under' ? 'b-red' : 'b-blue')}>
            {d.status} ({d.pct}%)</span>
          <div className="remaining">{d.remaining} {unit} remaining</div>
          <div className="meta">Difference {d.diff} {unit} · Fixed {today.fixed_targets[key]} {unit}</div>
        </section>
      })}
    </div>
  </>
}

function Logs({ data, refresh }) {
  const [error, setError] = useState('')
  const [busy, setBusy] = useState(false)
  async function remove(path) {
    setBusy(true)
    try {
      await request(path, {method:'DELETE'})
      refresh()
    } catch (e) { setError(e.message) }
    finally { setBusy(false) }
  }
  return <>
    {error && <p role="alert">{error}</p>}
    <div className="grid-2">{['food','exercise'].map(type => {
      const food = type === 'food'
      const rows = data[type + '_logs']
      const labels = food ? ['Raw text','Resolved','g','kcal / P / C','Conf.'] : ['Time','Min','RPE','Load']
      return <section key={type} className="card">
        <h2>{food ? 'Food' : 'Training'} Log (Selected Day)</h2>
        {rows.length ? <table>
          <thead><tr>{labels.map(label => <th key={label}>{label}</th>)}<th/></tr></thead>
          <tbody>{rows.map(row => <tr key={row.id}>
            {food ? <>
              <td>{row.raw_text}</td><td>{row.name ?? 'Unresolved'}</td><td>{row.quantity_g ?? '–'}</td>
              <td>{[row.kcal,row.protein_g,row.carb_g].map(n => n ?? '–').join(' / ')}</td>
              <td>{row.method} {row.confidence != null && Math.round(row.confidence * 100) + '%'}</td>
            </> : <>
              <td>{row.performed_at.slice(11,16)}</td><td>{row.duration_min}</td>
              <td>{row.rpe}</td><td>{row.session_rpe ?? '–'}</td>
            </>}
            <td><button className="btn-del" aria-label={'Delete ' + type + ' ' + row.id} disabled={busy}
              onClick={() => remove('/' + type + '/' + row.id)}>×</button></td>
          </tr>)}</tbody>
        </table> : <p className="meta">No entries for this day.</p>}
      </section>
    })}</div>
  </>
}

function shift(day, delta) {
  const d = new Date(day + 'T00:00:00Z')
  d.setUTCDate(d.getUTCDate() + delta)
  return d.toISOString().slice(0,10)
}

export default function Dashboard({ context }) {
  const [day, setDay] = useState(() => {
    const initial = new URLSearchParams(location.search).get('on_date')
    return /^\d{4}-\d{2}-\d{2}$/.test(initial) ? initial : context.default_date
  })
  const [data, setData] = useState(null)
  const [revision, setRevision] = useState(0)
  const [error, setError] = useState('')
  function refresh() { setRevision(n => n+1) }
  useEffect(() => {
    window.addEventListener('profile-updated', refresh)
    return () => window.removeEventListener('profile-updated', refresh)
  }, [])
  useEffect(() => {
    const controller = new AbortController()
    setError('')
    request('/summary?on_date=' + encodeURIComponent(day), {signal:controller.signal})
      .then(result => { if (!controller.signal.aborted) setData(result) })
      .catch(e => { if (!controller.signal.aborted) setError(e.message) })
    return () => controller.abort()
  }, [day, revision])

  return <main className="wrap">
    <style>{dashboardCss}</style>
    <div className="controls user">
      <span className="meta">{context.account.email}</span>
      <a className="btn" href="#profile">My profile</a>
      <button className="btn" onClick={signOut}>Sign out</button>
    </div>
    <header>
      <div>
        <h1>Training-Load-Driven Nutrient Requirements</h1>
        <p className="subtitle">Nutrition targets that move with training load</p>
        {context.demo && <div className="controls demo-links">{['Normal','Heavy','Deload'].map((name,i) =>
          <button key={name} onClick={() => setDay('2026-11-' + (14+7*i))}>{name} (Nov {14+7*i})</button>)}</div>}
      </div>
      <div className="controls">
        <button className="btn" onClick={() => setDay(shift(day,-1))}>← Prev</button>
        <input aria-label="Dashboard date" type="date" value={day} onChange={e => {if (e.target.value) setDay(e.target.value)}}/>
        <button className="btn" onClick={() => setDay(shift(day,1))}>Next →</button>
      </div>
    </header>
    {error ? <p role="alert">{error} <button className="btn" onClick={refresh}>Retry</button></p> :
      data?.today.date !== day ? <p role="status">Loading…</p> :
      <div key={day}>
        <div className="status-bar">{day} · {data.profile.weight_kg} kg · {data.profile.height_cm} cm · {data.profile.age}y · {data.profile.sex} · Activity {data.profile.activity_factor} · {data.food_count} foods</div>
        <Targets today={data.today}/>
        <div className="grid-2"><FoodForm day={day} refresh={refresh}/><TrainingForm day={day} refresh={refresh}/></div>
        <Trend series={data.series}/>
        <Logs data={data} refresh={refresh}/>
        <Transfers start={data.series[0].date} end={day} refresh={refresh}/>
      </div>}
  </main>
}
