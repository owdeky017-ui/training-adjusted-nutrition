import React, { useEffect, useRef, useState } from 'react'
import { post, request } from './api'
import ExercisePicker from './ExercisePicker'
import { HeartRateFields, readHeartRate } from './HeartRate'
import { sessionTypes } from './sessionLabels'

export function FoodForm({ day, refresh }) {
  const [text, setText] = useState('')
  const [preview, setPreview] = useState(null)
  const [index, setIndex] = useState(0)
  const [grams, setGrams] = useState('')
  const [message, setMessage] = useState('')
  const [busy, setBusy] = useState(false)
  const payload = { raw_text: text.trim(), on_date: day }
  const items = preview?.candidates
  const item = items?.[index]

  async function review(e) {
    e.preventDefault()
    if (busy) return
    if (!text.trim()) return setMessage('Enter a food name.')
    setBusy(true)
    setMessage('')
    try {
      const result = await post('/food/preview', payload)
      if (!result.needs_confirmation && result.entry.food_id != null) {
        await persist({})
        return
      }
      setPreview(result)
      setIndex(result.choose_food ? -1 : 0)
      setGrams(result.choose_food ? '' : result.candidates[0]?.quantity_g ?? '')
    } catch (e) { setMessage(e.message) }
    finally { setBusy(false) }
  }
  async function persist(selection) {
    await post('/food', { ...payload, ...selection })
    setPreview(null)
    setText('')
    setMessage(selection.unresolved ? 'Saved as unresolved.' : 'Food saved.')
    refresh()
  }
  async function save(unresolved) {
    if (busy) return
    setBusy(true)
    try {
      await persist(unresolved ? { unresolved: true } : { food_id: item.food_id, portion_id: item.portion_id, quantity_g: Number(grams) })
    } catch (e) { setMessage(e.message) }
    finally { setBusy(false) }
  }
  return <section className="card">
    <h2>Log Food (Free Text)</h2>
    <form onSubmit={review}>
      <input type="text" aria-label="Food entry" value={text} maxLength="120" placeholder="e.g. 200g chicken breast"
        disabled={busy} onChange={e => {setPreview(null); setText(e.target.value); setMessage('')}} required/>
      <button className="btn btn-primary" disabled={busy}>Add Food</button>
    </form>
    {items && <form className="review" onSubmit={e => { e.preventDefault(); save(false) }}>
      {items.length ? <>
        {preview.choose_food && <div role="status">{preview.notice}</div>}
        <select aria-label="Suggested foods" value={index} onChange={e => {
          const i = Number(e.target.value)
          setIndex(i)
          setGrams(items[i]?.quantity_g ?? '')
        }} disabled={busy}>
          {preview.choose_food && <option value={-1} disabled>Choose food and portion…</option>}
          {items.map((c,i) => <option value={i} key={c.food_id + ':' + i}>
            {[c.quantity_g == null ? 'Total weight required' : c.quantity_g + ' g', c.name, c.brand,
              c.portion_reference || c.catalogue || c.evidence.weight_source].filter(Boolean).join(' · ')}
          </option>)}
        </select>
        {preview.choose_food && item && <div className="portion-detail">
          <strong>{item.name}</strong> · {item.portion_reference || item.catalogue}
        </div>}
        <label>{item?.quantity_g == null ? 'Total grams' : 'Grams'} <input type="number" value={grams} min=".1" max="100000" step=".1" required disabled={!item || busy}
          onChange={e => setGrams(e.target.value)}/></label>
        <button className="btn btn-primary" disabled={!item || busy}>Confirm food</button>
      </> : <span role="status">{preview.notice || 'No food identified.'}</span>}
      <button type="button" className="btn" disabled={busy} onClick={() => save(true)}>Keep unresolved</button>
      <button type="button" className="btn" disabled={busy} onClick={() => {setPreview(null); setMessage('')}}>Cancel</button>
    </form>}
    <div role="status" className="feedback">{message}</div>
  </section>
}

const strengthFields = [
  {name: 'sets', label: 'Sets', min: 1, max: 100, step: 1},
  {name: 'reps', label: 'Reps per set', min: 1, max: 1000, step: 1},
  {name: 'weight_kg', label: 'Weight (kg)', min: 0, max: 2000, step: 0.01},
]
const distanceField = {name: 'distance_km', label: 'Distance (km)', min: 0.001, max: 1000, step: 0.001}
const energyField = {name: 'workout_kcal', label: 'Workout energy (kcal)', min: 0, max: 20000, step: 1}

function optionalFields(type) {
  if (type === 'strength') return [...strengthFields, energyField]
  if (type === 'running' || type === 'cycling') return [distanceField, energyField]
  return [energyField]
}

export function TrainingForm({ day, age, refresh, incoming, setIncoming }) {
  const [heartRevision, setHeartRevision] = useState(0)
  const section = useRef(null)
  const [sessionType, setSessionType] = useState('general')
  const fields = optionalFields(sessionType)
  const [exercise, setExercise] = useState(null)
  const [picking, setPicking] = useState(false)
  const [message, setMessage] = useState('')
  const [busy, setBusy] = useState(false)
  function choose(item) {
    setExercise(item)
    setPicking(false)
    setMessage('')
  }
  useEffect(() => {
    if (!incoming || busy) return
    choose(incoming)
    setIncoming(null)
    section.current.focus({preventScroll:true})
    section.current.scrollIntoView({block:'center'})
  }, [incoming, setIncoming, busy])
  async function submit(e) {
    e.preventDefault()
    if (busy || picking) return
    const form = e.currentTarget
    const inputs = [{name:'minutes', label:'Minutes', key:'duration_min'}, {name:'rpe', label:'RPE'}, ...fields]
    const values = {}
    for (const {name, label, key = name} of inputs) {
      const input = form.elements[name]
      if (!input.validity.valid) {
        input.focus()
        const step = input.step === '1' ? ' (whole numbers)' : ' in steps of ' + input.step
        return setMessage(label + ' must be ' + input.min + '–' + input.max + step + '.')
      }
      if (input.value !== '') values[key] = input.valueAsNumber
    }
    try { values.heart_rate = readHeartRate(form) }
    catch (error) { return setMessage(error.message) }
    setBusy(true)
    try {
      const result = await post('/exercise', {
        on_date: day, session_type: sessionType, exercise_id: exercise?.id, ...values,
      })
      form.reset()
      setHeartRevision(n => n + 1)
      setSessionType('general')
      setExercise(null)
      const score = result.trimp == null ? 'TRIMP unavailable.' : 'TRIMP ' + result.trimp + ' AU.'
      setMessage('Session saved. Load ' + result.session_rpe + ' (session-RPE). ' + score)
      refresh()
    } catch (error) { setMessage(error.message) }
    finally { setBusy(false) }
  }
  return <section className="card training-form" ref={section} tabIndex={-1}>
    <h2>Log Training Session (session-RPE)</h2>
    <a className="exercise-link library-link" href="#exercises">Open full library →</a>
    <ExercisePicker exercise={exercise} onChoose={choose} open={picking} disabled={busy}
      onOpen={value => { setPicking(value); setMessage('') }}/>
    <p className="meta">Enter minutes and RPE for the whole session.</p>
    <form onSubmit={submit} onInput={() => setMessage('')} noValidate>
      <label className="session-type">Session type
        <select name="sessionType" value={sessionType} disabled={busy}
          onChange={event => setSessionType(event.target.value)}>
          {Object.entries(sessionTypes).map(([value, name]) =>
            <option key={value} value={value}>{name}</option>)}
        </select>
      </label>
      <div className="training-inputs">
        <label>Minutes
          <input type="number" name="minutes" min="5" max="600" step="1" required placeholder="e.g. 60" disabled={busy}/>
        </label>
        <label>RPE
          <input type="number" name="rpe" min="1" max="10" step=".5" required placeholder="1–10" disabled={busy}/>
        </label>
      </div>
      <fieldset className="training-details" key={sessionType} disabled={busy}>
        <legend>Optional details</legend>
        <div className="training-inputs">
          {fields.map(({label, ...props}) => <label key={props.name}>{label}
            <input type="number" {...props}/>
          </label>)}
        </div>
        {sessionType === 'strength' && <p className="meta">Use the same reps and external weight for each set.</p>}
      </fieldset>
      <HeartRateFields key={heartRevision} age={age} busy={busy}/>
      <button className="btn btn-primary" disabled={busy || picking}>Add Session</button>
    </form>
    <div role="status" className="feedback">{message}</div>
  </section>
}

export function Transfers({ refresh, start, end }) {
  const [report, setReport] = useState(null)
  const [message, setMessage] = useState('')
  const [busy, setBusy] = useState(false)
  async function run(operation) {
    if (busy) return
    setBusy(true)
    setMessage('')
    try { await operation() }
    catch (e) { setMessage(e.message) }
    finally { setBusy(false) }
  }
  function preview(file) {
    setReport(null)
    if (!file) return
    run(async () => {
      if (file.size > 1000000) throw new Error('Choose a CSV smaller than 1 MB.')
      const csv_text = await file.text()
      if (csv_text.length > 250000) throw new Error('Use at most 250,000 characters per file.')
      const result = await post('/logs/csv/preview', {csv_text})
      setReport({...result, csv_text})
    })
  }
  function confirm() {
    run(async () => {
      const saved = await post('/logs/csv', {csv_text:report.csv_text})
      setReport(null)
      setMessage(`Imported ${saved.imported} ${saved.imported === 1 ? 'row' : 'rows'}.`)
      refresh()
    })
  }
  function download() {
    run(async () => {
      const file = await request('/logs/export.csv?start=' + start + '&end=' + end, {file:true})
      const link = document.createElement('a')
      link.href = URL.createObjectURL(file)
      link.download = 'personal-logs.csv'
      link.click()
      setTimeout(() => URL.revokeObjectURL(link.href), 5000)
    })
  }
  return <details className="card transfers">
    <summary>Import or export CSV</summary>
    <p className="meta">Import up to 500 rows and 250,000 characters. Use one unique ID per row in this order.</p>
    <p className="meta">The export is a report of saved values. It cannot be imported as a template.</p>
    <code>import_id,date,type,food,duration_min,rpe</code>
    <div className="controls">
      <input aria-label="Import CSV" type="file" accept=".csv,text/csv" disabled={busy}
        onChange={e => {preview(e.target.files[0]); e.target.value = ''}}/>
      <button className="btn" onClick={download} disabled={busy}>Export 28 days</button>
    </div>
    {report && <>
      {report.errors.map(e => <p role="alert" key={e.line}>Line {e.line} — {e.message}</p>)}
      <div className="rows">{report.rows.map(r => <div key={r.line}>{r.date} · {r.food || r.duration_min + ' minutes at RPE ' + r.rpe}
        {r.unresolved && ' (unresolved)'}</div>)}</div>
      <button disabled={busy || report.errors.length > 0} onClick={confirm} className="btn btn-primary">Import {report.rows.length} {report.rows.length === 1 ? 'row' : 'rows'}</button>
      <button className="btn" disabled={busy} onClick={() => setReport(null)}>Cancel import</button>
    </>}
    <div role="status">{message}</div>
  </details>
}
