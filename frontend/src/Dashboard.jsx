import React, { useEffect, useRef, useState } from 'react'
import Chart from './lineChart'
import { request, signOut } from './api'
import { FoodForm, TrainingForm, Transfers } from './Entries'
import dashboardCss from '../../static/index.css?inline'
import { ExerciseDetails } from './ExercisePicker'
import ExerciseLibrary from './ExerciseLibrary'
import { HeartRateLog } from './HeartRate'
import { LoadCard, LoadHistory, TrimpScore } from './LoadView'
import { sessionSources, sessionTypes } from './sessionLabels'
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

function Targets({ today, metric, select }) {
  return <>
    {today.incomplete_food_count > 0 && <p className="notice" role="status">
      {today.incomplete_food_count} incomplete food {today.incomplete_food_count === 1 ? 'entry' : 'entries'}. Totals are provisional.
    </p>}
    {today.false_green && <p className="notice">Protein is {today.fixed_deviation.protein_g.status} against the fixed target
      {' '}but {today.deviation.protein_g.remaining} g below the dynamic target.</p>}
    <div className="grid-4">
      <LoadCard today={today} metric={metric} select={select}/>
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

function FoodRecord({ row, busy, onRemove }) {
  const { identification, weight_source, missing_targets } = row.evidence
  return <li className="food-record">
    <div className="food-title">
      <strong>{row.name || row.raw_text}</strong>
      {row.quantity_g != null && <span>{row.quantity_g} g</span>}
      <button className="btn-del" aria-label={'Delete food ' + row.id} disabled={busy} onClick={onRemove}>×</button>
    </div>
    {row.name && <div className="food-raw">Entered as “{row.raw_text}”</div>}
    {row.method === 'unresolved' ? <div className="food-missing">{identification}</div> : <>
      <dl className="food-evidence">
        <div><dt>Identification</dt><dd>{identification}</dd></div>
        <div><dt>Weight source</dt><dd>{weight_source}</dd></div>
      </dl>
      {row.portion_reference && <div className="food-raw">{row.portion_reference}</div>}
      <div className="food-macros">{row.kcal ?? '–'} kcal · Protein {row.protein_g ?? '–'} g · Carbs {row.carb_g ?? '–'} g · Fat {row.fat_g ?? '–'} g</div>
      {missing_targets.length > 0 && <div className="food-missing">Missing {missing_targets.join(', ')}</div>}
    </>}
  </li>
}

function SessionDetails({ row }) {
  const values = []
  if (row.sets != null) values.push(row.sets + (row.sets === 1 ? ' set' : ' sets'))
  if (row.reps != null) values.push(row.reps + (row.reps === 1 ? ' rep per set' : ' reps per set'))
  if (row.weight_kg != null) values.push(row.weight_kg + ' kg')
  if (row.distance_km != null) values.push(row.distance_km + ' km')
  return <>
    {values.length > 0 && <div className="session-description">{values.join(' · ')}</div>}
    {row.volume_load != null && <div>Volume <strong>{row.volume_load} kg</strong></div>}
    {row.workout_kcal != null && <div>Reported workout energy <strong>{row.workout_kcal} kcal</strong></div>}
  </>
}

function sessionLabel(row) {
  return sessionTypes[row.session_type] ?? 'Type not recorded'
}

function Logs({ data, refresh }) {
  const [error, setError] = useState('')
  const [busy, setBusy] = useState(false)
  async function remove(path) {
    setError('')
    setBusy(true)
    try {
      await request(path, {method:'DELETE'})
      refresh()
    } catch (e) { setError(e.message) }
    finally { setBusy(false) }
  }
  return <>
    {error && <p role="alert">{error}</p>}
    <div className="grid-2">
      <section className="card">
        <h2>Food Log (Selected Day)</h2>
        {data.food_logs.length ? <ul className="food-records">
          {data.food_logs.map(row => <FoodRecord key={row.id} row={row} busy={busy}
            onRemove={() => remove('/food/' + row.id)}/>)}
        </ul> : <p className="meta">No entries for this day.</p>}
      </section>
      <section className="card">
        <h2>Training Log (Selected Day)</h2>
        {data.exercise_logs.length ? <ul className="training-records">
          {data.exercise_logs.map(row => <li className="training-record" key={row.id}>
            <div className="exercise-row">
              {row.exercise ? <ExerciseDetails exercise={row.exercise}/> : <strong>{sessionLabel(row)}</strong>}
              <button className="btn-del" aria-label={'Delete exercise ' + row.id} disabled={busy}
                onClick={() => remove('/exercise/' + row.id)}>×</button>
            </div>
            <p className="meta">
              {row.exercise && sessionLabel(row) + ' · '}
              {sessionSources[row.source] ?? 'Source not recorded'}
            </p>
            <SessionDetails row={row}/>
            <HeartRateLog rates={row.heart_rate}/>
            <TrimpScore row={row}/>
            <div className="session-values">
              <span>{row.performed_at.slice(0,10)}</span>
              <span>{row.duration_min ?? '–'} min</span><span>RPE {row.rpe ?? '–'}</span>
              <strong>Load {row.session_rpe ?? '–'} (session-RPE)</strong>
            </div>
          </li>)}
        </ul> : <p className="meta">No entries for this day.</p>}
      </section>
    </div>
  </>
}

function shift(day, delta) {
  const d = new Date(day + 'T00:00:00Z')
  d.setUTCDate(d.getUTCDate() + delta)
  return d.toISOString().slice(0,10)
}

function validDashboardDay(value) {
  // The earliest 28-day trend point also needs 27 days of training history.
  if (!/^\d{4}-\d{2}-\d{2}$/.test(value) || value < '0001-02-24') return false
  const parsed = new Date(value + 'T00:00:00Z')
  return Number.isFinite(parsed.getTime()) && parsed.toISOString().slice(0,10) === value
}

export default function Dashboard({ context, libraryOpen }) {
  const [incoming, setIncoming] = useState(null)
  const [loadMetric, setLoadMetric] = useState('session_rpe')
  function selectExercise(item) {
    setIncoming(item)
    location.hash = 'home'
  }
  const [day, setSelectedDay] = useState(() => {
    const initial = new URLSearchParams(location.search).get('on_date')
    return validDashboardDay(initial) ? initial : context.default_date
  })
  const [data, setData] = useState(null)
  const [revision, setRevision] = useState(0)
  const [error, setError] = useState('')
  function setDay(value) {
    if (validDashboardDay(value)) {
      setIncoming(null)
      setSelectedDay(value)
    }
  }
  useEffect(() => {
    // Replace invalid deep links so refresh and retry agree with the date shown.
    const url = new URL(location.href)
    if (url.searchParams.has('on_date') || day !== context.default_date) {
      url.searchParams.set('on_date', day)
      history.replaceState(history.state, '', url)
    }
  }, [day, context.default_date])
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

  // Keep the dashboard mounted while browsing so unsaved form fields survive the round trip.
  return <>
    <style>{dashboardCss}</style>
    {libraryOpen && <ExerciseLibrary day={day} onChoose={selectExercise}/>}
    <main className="wrap" hidden={libraryOpen}>
    <div className="controls user">
      <span className="meta">{context.account.email}</span>
      <a className="btn" href="#exercises">Exercise library</a>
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
        <div className="load-overview">
          <Targets today={data.today} metric={loadMetric} select={setLoadMetric}/>
          <LoadHistory today={data.today} series={data.series} metric={loadMetric}/>
        </div>
        <div className="grid-2">
          <FoodForm day={day} refresh={refresh}/>
          <TrainingForm day={day} age={data.profile.age} refresh={refresh} incoming={libraryOpen ? null : incoming} setIncoming={setIncoming}/>
        </div>
        <Trend series={data.series}/>
        <Logs data={data} refresh={refresh}/>
        <Transfers start={data.series[0].date} end={day} refresh={refresh}/>
      </div>}
    </main>
  </>
}
