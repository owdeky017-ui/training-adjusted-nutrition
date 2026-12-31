import React, { useState } from 'react'

const labels = { average:'Average', resting:'Resting', maximum:'Maximum' }
const sources = { manual:'Manual entry', device_reading:'Copied from device' }

export function HeartRateFields({ age, busy }) {
  const [estimateAge, setEstimateAge] = useState(null)
  const [hasReadings, setHasReadings] = useState(false)
  const canEstimate = age >= 18 && age <= 81

  function update(event) {
    const form = event.target.form
    const estimating = form.elements.maximumSource.value === 'estimate'
    if (event.target.name === 'maximumSource') setEstimateAge(estimating ? age : null)
    setHasReadings(Object.keys(labels).some(key => {
      const input = form.elements[key]
      return input.value !== '' || !input.validity.valid || form.elements[key+'Source'].value !== 'manual'
    }))
  }

  // A partial number such as "-" can change validity while the exposed value stays empty.
  return <details className="heart-input" onInput={update}>
    <summary>Heart rate <span>{hasReadings ? 'Included' : 'Optional'}</span></summary>
    <p className="meta">Enter any available values in bpm. TRIMP needs all three heart rates. Nutrition targets still use minutes × RPE.</p>
    {Object.entries(labels).map(([key,label]) => {
      const estimated = key === 'maximum' && estimateAge !== null
      return <div key={key} className="heart-pair">
        <label>{label} (bpm)
          <input type="number" min="1" max="300" step="0.1" name={key}
            data-age={estimated ? estimateAge : undefined} disabled={busy || estimated} hidden={estimated}/>
          {estimated && <span className="heart-estimate">Age {estimateAge} · Tanaka</span>}
        </label>
        <label>{label} source
          <select name={key+'Source'} disabled={busy}>
            {Object.entries(sources).map(([value,text]) => <option key={value} value={value}>{text}</option>)}
            {key === 'maximum' && (canEstimate || estimated) &&
              <option value="estimate">Estimate from age</option>}
          </select>
        </label>
      </div>
    })}
    {estimateAge !== null
      ? <p className="meta">The server will estimate maximum heart rate using 208 − 0.7 × {estimateAge}.
          This estimate uses the profile age for the selected date.</p>
      : <p className="meta">{canEstimate
          ? 'Leave maximum blank to skip it, or select Estimate from age.'
          : 'Age estimates are available for profile ages 18–81.'}</p>}
    <p className="meta">Device readings are copied by hand. This session saves the sources and the profile sex for that date.</p>
  </details>
}

export function readHeartRate(form) {
  const values = {}
  for (const [key,label] of Object.entries(labels)) {
    const input = form.elements[key]
    const source = form.elements[key+'Source'].value
    if (source === 'estimate') {
      values.estimate_for_age = Number(input.dataset.age)
      continue
    }
    if (!input.validity.valid || (source === 'device_reading' && !input.value)) {
      input.closest('details').open = true
      input.focus()
      throw new Error(label + ' heart rate needs a value from 1 to 300 bpm in steps of 0.1.')
    }
    if (input.value) values[key] = { bpm:input.valueAsNumber, source }
  }
  return Object.keys(values).length ? values : undefined
}

export function HeartRateLog({ rates }) {
  if (!rates) return null
  return <dl className="heart-log">
    {Object.entries(labels).map(([key,label]) => {
      const reading = rates[key]
      const source = reading?.source === 'tanaka_2001'
        ? 'Estimated · Tanaka, age ' + reading.age
        : sources[reading?.source] || 'Source unknown'
      return <div key={key}>
        <dt>{label}</dt>
        <dd>{reading ? <><strong>{reading.bpm} bpm</strong> · {source}</> : 'Not recorded'}</dd>
      </div>
    })}
  </dl>
}
