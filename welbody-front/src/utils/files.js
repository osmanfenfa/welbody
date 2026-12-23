// Open a PDF the API returned as a blob in a new tab (where it can be printed).
export function openBlob(response) {
  const url = URL.createObjectURL(response.data)
  const win = window.open(url, '_blank')
  if (!win) downloadBlob(response, 'document.pdf') // pop-up blocked: download instead
  setTimeout(() => URL.revokeObjectURL(url), 60_000)
}

export function downloadBlob(response, fallbackName) {
  const disposition = response.headers?.['content-disposition'] || ''
  const match = disposition.match(/filename="?([^"]+)"?/)
  const url = URL.createObjectURL(response.data)
  const a = document.createElement('a')
  a.href = url
  a.download = match?.[1] || fallbackName
  document.body.appendChild(a)
  a.click()
  a.remove()
  setTimeout(() => URL.revokeObjectURL(url), 10_000)
}

// Error bodies of blob requests arrive as blobs too; read the message out of them.
export async function blobErrorMessage(err, fallback) {
  const data = err?.response?.data
  if (data instanceof Blob) {
    try { return JSON.parse(await data.text()).detail || fallback } catch { return fallback }
  }
  const detail = data?.detail
  return typeof detail === 'string' ? detail : fallback
}

export function errorMessage(err, fallback = 'Something went wrong') {
  const detail = err?.response?.data?.detail
  if (typeof detail === 'string') return detail
  if (detail && typeof detail.message === 'string') return detail.message
  if (Array.isArray(detail)) return detail.map(d => d.msg?.replace(/^Value error, /, '')).join('; ')
  return fallback
}
