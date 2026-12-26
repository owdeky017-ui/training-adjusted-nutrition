export const channel = 'BroadcastChannel' in window ? new BroadcastChannel('fyp-account') : null
let accountId

export function bindAccount(account) {
  accountId = account?.id
}

export function reloadSession() {
  // Clear a profile or registration hash and always fetch a fresh account.
  history.replaceState(null, '', location.pathname)
  location.reload()
}

export function changed() {
  channel?.postMessage('changed')
  reloadSession()
}

export async function request(url, { method = 'GET', body, signal, file = false } = {}) {
  const headers = { 'X-Requested-With': 'XMLHttpRequest' }
  if (accountId != null) headers['X-Account-ID'] = String(accountId)
  if (body) headers['Content-Type'] = 'application/json'
  const response = await fetch('/api' + url, {
    method, signal, headers, credentials: 'same-origin', body: JSON.stringify(body),
  })
  if (!response.ok) {
    if (response.status === 401 && accountId != null) reloadSession()
    const error = await response.json().catch(() => ({}))
    throw new Error(typeof error.detail === 'string' ? error.detail : 'Check your entry and try again.')
  }
  return file ? response.blob() : response.json()
}

export const post = (url, body) => request(url, { method: 'POST', body })

export async function signOut() {
  try {
    await post('/auth/logout')
    changed()
  } catch (error) {
    window.alert(error.message)
  }
}
