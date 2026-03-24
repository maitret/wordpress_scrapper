import axios from 'axios'

const api = axios.create({
  baseURL: '/',
  timeout: 30000,
})

export function startScrape(config) {
  return api.post('/scrape', config)
}

export function getJobStatus(jobId) {
  return api.get(`/status/${jobId}`)
}

export function listJobs(limit = 50, offset = 0) {
  return api.get('/jobs', { params: { limit, offset } })
}

export function deleteJob(jobId) {
  return api.delete(`/jobs/${jobId}`)
}

export function getDownloadUrl(jobId) {
  return `/download/${jobId}`
}

export default api
