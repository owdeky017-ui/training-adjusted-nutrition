import React, { useEffect, useRef, useState } from 'react'
import { request } from './api'
import { exerciseSearch } from './exerciseSearch'
import './library.css'

const initialFilters = { q:'', muscle:'', equipment:'', level:'', page:1 }

function label(value) {
  if (!value) return 'Not recorded'
  return value.charAt(0).toUpperCase() + value.slice(1)
}

function equipmentLabel(value) {
  return value === 'none' ? 'No equipment' : label(value)
}

function muscles(values) {
  return values?.length ? values.map(label).join(', ') : 'Not recorded'
}

// A response is usable only for its own URL. Aborting also stops slow results
// from replacing the current page or the exercise that the user just selected.
function useLibraryRequest(url, delay = 0) {
  const [result, setResult] = useState(null)
  const [attempt, setAttempt] = useState(0)
  useEffect(() => {
    if (!url) return
    const controller = new AbortController()
    const { signal } = controller
    const timer = setTimeout(async () => {
      try {
        const data = await request(url, { signal })
        if (!signal.aborted) setResult({ url, data })
      } catch (error) {
        if (!signal.aborted) setResult({ url, error:error.message })
      }
    }, delay)
    return () => { clearTimeout(timer); controller.abort() }
  }, [url, delay, attempt])
  function retry() {
    setResult(null)
    setAttempt(n => n + 1)
  }
  return { ...(result?.url === url ? result : {}), retry }
}

function Failure({ result }) {
  return <p role="alert" className="lib-error">{result.error}
    <button className="btn" onClick={result.retry}>Retry</button>
  </p>
}

function Filter({ title, name, values, filters, change, format = label }) {
  return <label>{title}
    <select value={filters[name]} onChange={event => change(name, event.target.value)}>
      <option value="">All</option>
      {values.map(value => <option key={value} value={value}>{format(value)}</option>)}
    </select>
  </label>
}

function Detail({ item, day, select }) {
  const facts = [
    ['Primary muscles', muscles(item.primary_muscles)],
    ['Secondary muscles', item.secondary_muscles?.length === 0 ? 'None listed' : muscles(item.secondary_muscles)],
    ['Equipment', equipmentLabel(item.equipment)], ['Difficulty', label(item.level)],
    ['Category', label(item.category)], ['Mechanics', label(item.mechanic)],
    ['Force', label(item.force)], ['MET', item.met ?? 'Not recorded'],
  ]
  return <>
    <div className="lib-detail-top">
      <span className="lib-kicker">Exercise details</span>
      <span className="lib-id">#{item.id}</span>
    </div>
    <h2>{item.name}</h2>
    <div className="lib-origin">Source · {item.catalogue || 'Local catalogue'}</div>
    <button className="lib-add" onClick={() => select(item)}>
      <span aria-hidden="true">＋</span> Add to training
    </button>
    <p className="lib-help">Opens your session for {day}. Save it on the dashboard.</p>
    <dl>{facts.map(([key, value]) => <div key={key}><dt>{key}</dt><dd>{value}</dd></div>)}</dl>
    <div className="lib-placeholder">
      <svg viewBox="0 0 24 24" width="22" height="22" fill="none" stroke="currentColor"
        strokeWidth="1.6" strokeLinejoin="round" aria-hidden="true">
        <rect x="2" y="5" width="14" height="14" rx="3"/><path d="M16 10l6-3v10l-6-3"/>
      </svg>
      <span>Video demonstration unavailable</span>
    </div>
    <h3>Instructions</h3>
    {item.instructions?.length
      ? <ol>{item.instructions.map((step,i) => <li key={i}>{step}</li>)}</ol>
      : <p className="lib-empty-note">No instructions recorded for this exercise.</p>}
  </>
}

export default function ExerciseLibrary({ day, onChoose }) {
  const [filters, setFilters] = useState(initialFilters)
  const [selected, setSelected] = useState(null)
  const [showDetail, setShowDetail] = useState(false)
  const [compact, setCompact] = useState(() => window.matchMedia('(max-width: 760px)').matches)
  const heading = useRef(null)
  const panel = useRef(null)
  const list = useRef(null)
  const options = useLibraryRequest('/exercises/filters')
  const { term, truncated } = exerciseSearch(filters.q)
  const query = new URLSearchParams({ ...filters, q:term })
  const results = useLibraryRequest('/exercises/library?' + query, term ? 180 : 0)
  const { items = [], page, page_size:size, total } = results.data || {}
  const active = items.find(item => item.id === selected) || (compact ? null : items[0])
  const detail = useLibraryRequest(active && '/exercises/' + active.id)
  const start = (page - 1) * size

  useEffect(() => {
    heading.current.focus()
    window.scrollTo(0, 0)
    const media = window.matchMedia('(max-width: 760px)')
    const resize = () => setCompact(media.matches)
    media.addEventListener('change', resize)
    return () => media.removeEventListener('change', resize)
  }, [])

  function update(next) {
    panel.current.scrollTop = 0
    setFilters(next)
    setSelected(null)
    setShowDetail(false)
  }
  function change(key, value) {
    // Preserve the typed text, current page and selection when the server query is unchanged.
    if (key === 'q' && exerciseSearch(value).term === term) {
      setFilters({ ...filters, q:value })
      return
    }
    update({ ...filters, [key]:value, page:1 })
  }
  function move(delta) {
    update({ ...filters, page:page + delta })
    list.current.scrollIntoView({block:'start'})
  }
  function open(id) {
    setSelected(id)
    setShowDetail(true)
    panel.current.scrollTop = 0
    if (compact) {
      requestAnimationFrame(() => {
        panel.current?.focus()
        window.scrollTo(0, 0)
      })
    }
  }
  function backToResults() {
    setShowDetail(false)
    requestAnimationFrame(() => list.current?.querySelector('[aria-pressed="true"]')?.focus())
  }
  return <main className={'library' + (showDetail ? ' lib-show-detail' : '')}>
    <nav><a href="#home">← Dashboard</a><span>Training session · {day}</span></nav>
    <div className="lib-header">
      <div>
        <span className="lib-kicker">Training &amp; Nutrition</span>
        <h1 ref={heading} tabIndex={-1}>Exercise library</h1>
      </div>
      <button className="lib-clear" onClick={() => update(initialFilters)}>Clear filters</button>
    </div>
    <div className="lib-filters">
      <label>Search exercises
        <input type="search" maxLength={100} value={filters.q} placeholder="Name, muscle or equipment"
          onChange={event => change('q', event.target.value)}/>
      </label>
      <Filter title="Primary muscle" name="muscle" values={options.data?.muscles || []} {...{filters,change}}/>
      <Filter title="Equipment" name="equipment" format={equipmentLabel} values={options.data?.equipment || []} {...{filters,change}}/>
      <Filter title="Difficulty" name="level" values={options.data?.levels || []} {...{filters,change}}/>
    </div>
    {truncated && <p className="lib-help">Only the first five words are used.</p>}
    {options.error && <Failure result={options}/>}
    <div className="lib-grid">
      <section ref={list} className="lib-list" aria-label="Library results">
        {results.error ? <Failure result={results}/> : !results.data ? <p role="status">Finding exercises…</p>
          : !items.length ? <div className="lib-empty">
              <h2>No exercises found</h2>
              <p>Try a shorter name or remove a filter.</p>
              <button className="btn" onClick={() => update(initialFilters)}>Show all exercises</button>
            </div> : <>
          <div className="lib-list-top">
            <span role="status">{start + 1}–{start + items.length} of {total} exercises</span>
            <span>Page {page} / {Math.ceil(total / size)}</span>
          </div>
          <div className="lib-results">
            {items.map(item => <button key={item.id} className="lib-row"
              aria-pressed={item.id === active?.id} onClick={() => open(item.id)}>
              <span>
                <strong>{item.name}</strong>
                <span className="lib-caption">{muscles(item.primary_muscles)} · {equipmentLabel(item.equipment)}</span>
                <span className="lib-reference">{item.catalogue || 'Local catalogue'} · #{item.id}</span>
              </span>
              <span className="lib-level">{item.level ? label(item.level) : 'Difficulty unknown'}</span>
              <span className="lib-arrow" aria-hidden="true">›</span>
            </button>)}
          </div>
          <div className="lib-pages">
            <button className="btn" disabled={page === 1} onClick={() => move(-1)}>← Previous</button>
            <button className="btn" disabled={start + size >= total} onClick={() => move(1)}>Next →</button>
          </div>
        </>}
      </section>
      <section ref={panel} className="lib-detail" aria-label="Exercise details" tabIndex={-1}>
        <button className="lib-back" onClick={backToResults}>← Back to results</button>
        {!active ? <p className="lib-empty-note">Select an exercise to view its details.</p>
          : detail.error ? <Failure result={detail}/>
          : detail.data ? <Detail item={detail.data} day={day} select={onChoose}/>
          : <p role="status">Loading details…</p>}
      </section>
    </div>
  </main>
}
