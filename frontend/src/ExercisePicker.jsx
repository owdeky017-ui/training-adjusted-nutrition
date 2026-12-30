import React, { useEffect, useState } from 'react'
import { request } from './api'
import { exerciseSearch } from './exerciseSearch'

function title(text) {
  return text.charAt(0).toUpperCase() + text.slice(1)
}

export function ExerciseDetails({ exercise }) {
  const equipment = exercise.equipment === 'none' ? 'No equipment' :
    exercise.equipment ? title(exercise.equipment) : 'Equipment unavailable'
  const muscles = exercise.primary_muscles.map(title).join(', ') || 'Muscles unavailable'
  const met = exercise.met == null ? 'MET unavailable' : exercise.met + ' MET'
  return <span className="exercise-details">
    <strong>{exercise.name}</strong>
    <span>{equipment} · {muscles} · {met}{exercise.catalogue && ' · ' + exercise.catalogue}</span>
  </span>
}

export default function ExercisePicker({ exercise, onChoose, open, onOpen, disabled }) {
  const [query, setQuery] = useState('')
  const [results, setResults] = useState(null)
  const [retry, setRetry] = useState(0)
  const { term, truncated } = exerciseSearch(query)
  const pending = results?.term !== term
  const items = results?.items

  useEffect(() => {
    if (!open) return
    const controller = new AbortController()
    const { signal } = controller
    const timer = setTimeout(async () => {
      try {
        const items = await request('/exercises?q=' + encodeURIComponent(term), {signal})
        if (!signal.aborted) setResults({term, items})
      } catch (e) {
        if (!signal.aborted) setResults({term, error:e.message})
      }
    }, term ? 180 : 0)
    return () => { clearTimeout(timer); controller.abort() }
  }, [open, term, retry])

  function openPicker() {
    setResults(null)
    setQuery('')
    onOpen(true)
  }

  return <div className="exercise-picker">
    <div className="exercise-toolbar">
      <span>Exercise <span className="optional">(optional)</span></span>
      {!open && <button type="button" className="exercise-link" disabled={disabled}
        onClick={openPicker}>{exercise ? 'Change exercise' : 'Browse exercises'}</button>}
      {open && <button type="button" className="exercise-link" onClick={() => onOpen(false)}>Cancel</button>}
    </div>
    {open ? <>
      <input type="search" autoFocus aria-label="Search exercises" maxLength={100}
        placeholder="Search by name, equipment or muscle" value={query}
        onKeyDown={e => { if (e.key === 'Escape') onOpen(false) }}
        onChange={e => setQuery(e.target.value)}/>
      {truncated && <div className="meta">Only the first five words are used.</div>}
      {items?.length === 20 && !pending &&
        <p className="meta" role="status">Showing up to 20 results. Refine your search to narrow the list.</p>}
      {items?.length ? (
        <div className="exercise-results" role="group" aria-label="Exercise results" aria-busy={pending}>
          {items.map(item => <button key={item.id} type="button" disabled={pending} onClick={() => onChoose(item)}>
            <ExerciseDetails exercise={item}/>
          </button>)}
        </div>
      ) : pending ? <p role="status">Searching…</p>
        : results.error ? <div role="alert">{results.error} <button type="button" className="exercise-link"
          onClick={() => { setResults(null); setRetry(n => n+1) }}>Retry search</button></div>
        : <p role="status">No exercises found. Try another term or cancel to continue.</p>}
    </> : exercise ? <div className="exercise-choice">
      <ExerciseDetails exercise={exercise}/>
      <button type="button" className="exercise-link" disabled={disabled} onClick={() => onChoose(null)}>Clear</button>
    </div> : <div className="meta">You can save a session without choosing an exercise.</div>}
  </div>
}
