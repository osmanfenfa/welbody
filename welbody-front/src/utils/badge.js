// True when the API refused an ID-card sign-in only because the device is new for
// that card: the card is valid and the owner's password is needed once.
export function needsPassword(err) {
  return err?.response?.status === 428 && err.response.data?.detail?.code === 'password_required'
}

export function cardHolderName(err) {
  return err?.response?.data?.detail?.name || ''
}
