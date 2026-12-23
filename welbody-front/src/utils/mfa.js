// The API answers 428 after a correct password when a second step is needed.
const detail = (err) => (err?.response?.status === 428 ? err.response.data?.detail : null)

export const mfaChallenge = (err) => {
  const d = detail(err)
  return d && (d.code === 'mfa_required' || d.code === 'mfa_setup_required')
    ? { setup: d.code === 'mfa_setup_required', token: d.mfa_token, name: d.name }
    : null
}
