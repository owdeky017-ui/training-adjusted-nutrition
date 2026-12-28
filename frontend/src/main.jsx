import React, { useEffect, useState } from 'react'
import { createRoot } from 'react-dom/client'
import { bindAccount, channel, reloadSession, request } from './api'
import { Account, Profile } from './Profile'
import Dashboard from './Dashboard'

function App() {
  const [context, setContext] = useState()
  const [error, setError] = useState('')
  const [page, setPage] = useState(location.hash)
  useEffect(() => {
    const navigate = () => setPage(location.hash)
    const restore = event => { if (event.persisted) location.reload() }
    const sync = event => {
      if (event.data === 'profile-updated') window.dispatchEvent(new Event('profile-updated'))
      else reloadSession()
    }
    channel?.addEventListener('message', sync)
    window.addEventListener('hashchange', navigate)
    window.addEventListener('pageshow', restore)
    request('/context').then(data => {
      bindAccount(data.account)
      setContext(data)
    }).catch(e => setError(e.message))
    return () => {
      channel?.removeEventListener('message', sync)
      window.removeEventListener('hashchange', navigate)
      window.removeEventListener('pageshow', restore)
    }
  }, [])

  if (error) return <p role="alert">{error} <button onClick={() => location.reload()}>Retry</button></p>
  if (!context) return <p role="status">Loading…</p>
  const { account } = context
  if (!account?.profile_ready) return <Account key={page} account={account} signup={page === '#register' && !account}/>
  if (page === '#profile') return <Profile account={account}/>
  return <Dashboard context={context} libraryOpen={page === '#exercises'}/>
}

createRoot(document.getElementById('root')).render(<App/>)
