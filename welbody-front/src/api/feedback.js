import client from './client'
export const submitFeedback   = (d) => client.post('/feedback', d)
export const myFeedback       = () => client.get('/feedback/mine')
export const listFeedback     = (p) => client.get('/feedback', { params: p })
export const respondFeedback  = (id, d) => client.patch(`/feedback/${id}`, d)
