import React, { useEffect, useState } from 'react'
import { changed, channel, post, request, signOut } from './api'
import accountCss from '../../static/account.css?inline'
import profileCss from '../../static/profile.css?inline'

const activity = { '1.2': 'Sedentary', '1.375': 'Lightly active', '1.55': 'Moderately active',
  '1.725': 'Very active', '1.9': 'Extremely active' }

function Fields({ current = {} }) {
  const extra = current.activity_factor && !activity[current.activity_factor]
  return <>
    <div className="pair">
      <label className="field">Weight (kg)<input name="weight_kg" type="number" step="0.1" min="0.1" max="700" defaultValue={current.weight_kg} required/></label>
      <label className="field">Height (cm)<input name="height_cm" type="number" step="0.1" min="0.1" max="300" defaultValue={current.height_cm} required/></label>
    </div>
    <div className="pair">
      <label className="field">Age (years)<input name="age" type="number" min="1" max="120" defaultValue={current.age} required/></label>
      <label className="field">Sex for BMR<select name="sex" defaultValue={current.sex ?? ''} required>
        <option value="">Select</option><option value="female">Female</option><option value="male">Male</option>
      </select></label>
    </div>
    <label className="field">Usual activity level<select name="activity_factor" defaultValue={current.activity_factor ?? ''} required>
      <option value="">Select activity level</option>
      {extra && <option value={current.activity_factor}>{current.activity_factor}</option>}
      {Object.entries(activity).map(([v, name]) => <option value={v} key={v}>{name}</option>)}
    </select></label>
  </>
}

export function Account({ signup, account }) {
  const [error, setError] = useState('')
  const [show, setShow] = useState(false)
  const [busy, setBusy] = useState(false)
  const mode = account ? 'setup' : signup ? 'register' : 'login'
  async function submit(event) {
    event.preventDefault()
    const form = event.currentTarget
    const values = Object.fromEntries(new FormData(form))
    if (signup && values.password !== form.elements.confirm.value) return setError('The passwords do not match.')
    delete values.confirm
    setBusy(true)
    try {
      await post('/auth/' + mode, values)
      changed()
    } catch (e) {
      setError(e.message)
      setBusy(false)
    }
  }
  return <>
    <style>{accountCss + '#root{display:contents} .field input,.field select{margin-top:7px}'}</style>
    <main>
    <aside>
      <div className="brand">
        <svg viewBox="0 0 36 36" aria-hidden="true"><rect width="36" height="36" rx="10" fill="#326af0"/><path d="M5 19h6l4-9 5 16 4-10h7" fill="none" stroke="white" strokeWidth="2.6" strokeLinecap="round" strokeLinejoin="round"/></svg>
        Training &amp; Nutrition
      </div>
      <div className="pitch">Training days.<br/>Rest days.<br/><span>Different targets.</span></div>
      <p>Log your sessions and meals to see how your daily nutrition targets change with your training.</p>
      <svg className="chart" viewBox="0 0 430 206" aria-hidden="true">
        <defs>
          <linearGradient id="area" x1="0" x2="0" y1="0" y2="1"><stop stopColor="#4ea6ff" stopOpacity=".55"/><stop offset="1" stopColor="#3173f4" stopOpacity=".12"/></linearGradient>
          <pattern id="grid" width="48" height="40" patternUnits="userSpaceOnUse"><path d="M0 40V0h48" fill="none" stroke="#fff" strokeOpacity=".15"/></pattern>
        </defs>
        <rect width="430" height="206" fill="url(#grid)"/>
        <path d="M-4 155L55 120 103 138 153 89 208 108 263 49 313 71 367 32 435 58V210H-4Z" fill="url(#area)"/>
        <path d="M-4 155L55 120 103 138 153 89 208 108 263 49 313 71 367 32 435 58" stroke="#98dbff" fill="none" strokeWidth="3" strokeLinejoin="round"/>
        <path d="M-4 97L55 86 103 102 153 123 208 120 263 104 313 116 367 78 435 84" stroke="#fff" strokeOpacity=".48" strokeDasharray="5 6" fill="none" strokeWidth="2"/>
        <circle cx="263" cy="49" r="13" fill="#b9e8ff" opacity=".23"/><circle cx="263" cy="49" r="6" fill="#fff"/>
      </svg>
    </aside>
    <section>
      <h1>{account ? 'Set your baseline' : signup ? 'Create your account' : 'Welcome back'}</h1>
      <p>{account ? 'Enter your measurements and usual activity level.' : 'Track your sessions, meals and daily targets.'}</p>
      <form onSubmit={submit}>
        {account ? <Fields/> : <>
          <div className="field"><label htmlFor="email">Email address</label>
            <input id="email" name="email" type="email" autoComplete="username" required/></div>
          <div className="field"><label htmlFor="password">Password</label>
            <div className="pass"><input id="password" name="password" type={show ? 'text' : 'password'}
              minLength={signup ? 15 : undefined} maxLength="128" autoComplete={signup ? 'new-password' : 'current-password'} required/>
              <button type="button" onClick={() => setShow(!show)}>{show ? 'Hide' : 'Show'}</button>
            </div>
            {signup && <small>Use 15–128 characters.</small>}
          </div>
          {signup && <label className="field">Confirm password<input type="password" name="confirm" autoComplete="new-password" required/></label>}
        </>}
        {error && <p role="alert">{error}</p>}
        <button className="primary" disabled={busy}>{account ? 'Open dashboard' : signup ? 'Create account' : 'Sign in'}</button>
      </form>
      <p className="foot">{account ? <button onClick={signOut}>Sign out</button> :
        signup ? <a href="#login">Sign in</a> : <a href="#register">Create account</a>}</p>
    </section>
    </main>
  </>
}

function WeightTrend({ history }) {
  const values = history.map(entry => entry.weight_kg)
  const low = Math.min(...values)
  const high = Math.max(...values)
  const delta = Number((values.at(-1) - values[0]).toFixed(2))
  const points = values.map((value,i) => [
    5 + 110 * i / Math.max(1, values.length - 1),
    high === low ? 25 : 44 - (value - low) * 38 / (high - low)
  ])
  return <div className="metric">
    <div className="row">
      <div><p>Current weight</p><span id="weightValue">{values.at(-1)}</span> kg</div>
      {points.length > 1 && <svg id="spark" viewBox="0 0 120 50" role="img" aria-label="Weight by saved profile, oldest to newest">
        <polyline points={points.map(p => p.join(',')).join(' ')} stroke="#98dbff" fill="none" strokeWidth="3" strokeLinejoin="round"/>
        <circle cx={points.at(-1)[0]} cy={points.at(-1)[1]} r="4" fill="white"/>
      </svg>}
    </div>
    <p>{points.length === 1 ? 'Your starting measurement' :
      (delta > 0 ? '+' : '') + delta + ' kg since your initial profile'}</p>
  </div>
}

export function Profile({ account }) {
  const [data, setData] = useState()
  const [message, setMessage] = useState('')
  const [busy, setBusy] = useState(false)
  const [dirty, setDirty] = useState(false)
  const [reload, setReload] = useState(0)
  useEffect(() => {
    const controller = new AbortController()
    request('/profile', {signal: controller.signal}).then(d => {
      if (controller.signal.aborted) return
      setData(d)
      setDirty(false)
      setMessage('')
    }).catch(e => { if (!controller.signal.aborted) setMessage(e.message) })
    return () => controller.abort()
  }, [reload])

  async function save(e) {
    e.preventDefault()
    const values = Object.fromEntries(new FormData(e.currentTarget))
    setBusy(true)
    try {
      const updated = await request('/profile', {method:'PUT', body:{...values, version:data.version}})
      setData(updated)
      setMessage('Profile saved.')
      setDirty(false)
      channel?.postMessage('profile-updated')
    } catch (e) {
      setMessage(e.message)
    } finally { setBusy(false) }
  }
  return <>
    <style>{profileCss + ' label.field{display:block} .field input,.field select{margin-top:6px}'}</style>
    <nav><div className="wrap row"><a className="brand" href="#home">Training &amp; Nutrition</a>
      <div className="account"><span className="email">{account.email}</span><button className="link" onClick={signOut}>Sign out</button></div>
    </div></nav>
    <main className="wrap">
      <a className="back" href="#home">← Dashboard</a>
      <header><h1>My profile</h1><p>These details set your baseline for daily energy, protein and carbohydrate targets.</p></header>
      {message && <p role="status">{message}</p>}
      <button className="link" disabled={busy} onClick={() => {setData(null); setReload(n => n+1)}}>Reload saved profile</button>
      {!data && !message && <p role="status">Loading profile…</p>}
      {data && <div className="grid">
        <section className="card"><h2>Measurements &amp; activity</h2>
          <form key={data.version} onSubmit={save} onChange={() => setDirty(true)}
                onReset={() => {setDirty(false); setMessage('')}}>
            <fieldset disabled={busy}>
              <Fields current={data.current}/>
              <p>Changes apply from {data.effective_on}. Saving again today replaces today's entry.</p>
              <div className="row actions">
                <button className="primary" disabled={!dirty}>Save changes</button>
                <button type="reset" className="link" disabled={!dirty}>Discard edits</button>
              </div>
            </fieldset>
          </form>
        </section>
        <section className="card"><h2>Profile history</h2>
          <WeightTrend history={data.history}/>
          <div id="entries">{[...data.history].reverse().map((p,i) =>
            <details key={p.effective_from ?? 'initial'}>
              <summary>{p.effective_from ?? 'Initial baseline'}{i === 0 && <span className="tag">Current</span>}
                <strong>{p.weight_kg} kg</strong></summary>
              <dl><dt>Height</dt><dd>{p.height_cm} cm</dd><dt>Age</dt><dd>{p.age}</dd>
                <dt>Sex for BMR</dt><dd>{p.sex}</dd><dt>Activity</dt><dd>{activity[p.activity_factor] ?? p.activity_factor}</dd></dl>
            </details>)}</div>
        </section>
      </div>}
    </main>
  </>
}
