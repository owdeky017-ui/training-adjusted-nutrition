import React, { useEffect, useRef } from 'react'
import Chart from './lineChart'

const names = { session_rpe:'session-RPE', trimp:'TRIMP' }

export function LoadCard({ today, metric, select }) {
  const load = metric === 'trimp' ? today.trimp : today.load
  const incomplete = load.phase === 'incomplete'
  return <section className="card load-card">
    <h2>Training Load ({names[metric]})</h2>
    <div aria-live="polite">
      <div className="big">{incomplete ? 'Unavailable' : load.ratio == null ? 'No baseline' : load.ratio + '×'}</div>
      <span className={'badge ' + (incomplete ? 'load-gap' : 'b-blue')}>{load.phase}</span>
      <p className="meta">Acute {load.acute ?? '—'} · Chronic {load.chronic ?? '—'}</p>
    </div>
    <div className="load-switch" role="group" aria-label="Training load metric">
      {Object.entries(names).map(([key,label]) =>
        <button key={key} type="button" aria-pressed={metric === key} onClick={() => select(key)}>{label}</button>)}
    </div>
  </section>
}

function LoadChart({ series, metric }) {
  const canvas = useRef()
  const heart = metric === 'trimp'
  const label = names[metric] + ' ACWR'
  const color = heart ? '#0f766e' : '#2563eb'
  const available = series.some(day => (heart ? day.trimp : day).ratio != null)
  useEffect(() => {
    if (!available) return
    const chart = new Chart(canvas.current, {
      type:'line',
      data:{
        labels:series.map(day => day.date.slice(5)),
        datasets:[{
          label, data:series.map(day => (heart ? day.trimp : day).ratio),
          borderColor:color, pointBackgroundColor:color, borderWidth:2,
          spanGaps:false, pointRadius:2, pointHoverRadius:4,
        }],
      },
      options:{
        animation:false, maintainAspectRatio:false,
        interaction:{mode:'index', intersect:false},
        plugins:{legend:{display:false}},
        scales:{
          x:{grid:{display:false},ticks:{maxTicksLimit:6, maxRotation:0}},
          y:{beginAtZero:true,ticks:{maxTicksLimit:5,callback:n => n + '×'}},
        },
      },
    })
    return () => chart.destroy()
  }, [series, available, label, heart, color])
  return <div className="load-plot">
    <div className="load-key">
      <h2>{series.length}-day load ratio</h2>
      <span style={{color}}>{label}</span>
    </div>
    {available
      ? <div className="load-canvas"><canvas ref={canvas} aria-label={label + ' trend'} role="img"/></div>
      : <p className="load-empty">No ratios available for these dates.</p>}
    <p>7-day total ÷ 28-day weekly mean. {heart && 'Incomplete windows leave gaps. '}
      Nutrition targets use session-RPE.</p>
  </div>
}

export function LoadHistory({ today, series, metric }) {
  const { coverage, daily, phase } = today.trimp
  return <section className="card load-history" aria-label="Training load history">
    <LoadChart series={series} metric={metric}/>
    <div className="load-coverage">
      <h2>TRIMP coverage <span>Scored / total sessions</span></h2>
      <dl>
        {[['day','Selected day'],['7d','Last 7 days'],['28d','Last 28 days']].map(([key,label]) => {
          const {covered,total} = coverage[key]
          return <div key={key}>
            <dt>{label}</dt>
            <dd className={covered < total ? 'load-gap' : ''}>{covered} / {total}</dd>
          </div>
        })}
      </dl>
      <p>{!coverage.day.total ? 'No sessions logged on this day.' :
        daily == null ? 'Selected day incomplete.' : 'Selected day · ' + daily + ' AU.'}
        {phase === 'incomplete' && ' Missing scores prevent a TRIMP ratio.'}</p>
    </div>
  </section>
}

export function TrimpScore({ row }) {
  return <div className={'trimp-score' + (row.trimp == null ? ' missing' : '')}>
    <strong>TRIMP {row.trimp == null ? 'unavailable' : row.trimp + ' AU'}</strong>
    {row.trimp_reason && <span>{row.heart_rate ? row.trimp_reason : 'No heart rate recorded for this session.'}</span>}
  </div>
}
