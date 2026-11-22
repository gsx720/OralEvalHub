import axios from 'axios'

const apiClient = axios.create({
  baseURL: '/api',
  timeout: 120000
})

apiClient.interceptors.request.use((config) => {
  const token = localStorage.getItem('token') || ''
  if (token) {
    config.headers = config.headers || {}
    config.headers.Authorization = `Bearer ${token}`
  }
  return config
})

apiClient.interceptors.response.use(
  (res) => {
    const body = res.data
    if (body && typeof body.code === 'number' && body.code !== 0) {
      return Promise.reject(new Error(body.message || '请求失败'))
    }
    return body?.data !== undefined ? { ...res, data: body.data } : res
  },
  (error) => {
    if (error.response?.status === 401) {
      localStorage.removeItem('token')
      localStorage.removeItem('displayName')
      if (!window.location.hash.includes('login')) {
        window.location.hash = '#/login'
      }
    }
    return Promise.reject(error)
  }
)

export const login = (username, password) =>
  apiClient.post('/auth/login', { username, password })

export const register = (username, password, displayName) =>
  apiClient.post('/auth/register', { username, password, displayName })

export const listPackages = () => apiClient.get('/packages')
export const getQuota = () => apiClient.get('/quota/me')
export const createOrder = (packageId, idempotentKey) =>
  apiClient.post('/orders', { packageId, idempotentKey })
export const listMyOrders = () => apiClient.get('/orders/mine')
export const getDashboard = () => apiClient.get('/dashboard/me')

export const createSession = (topicTitle) =>
  apiClient.post('/sessions', { topicTitle })

export const submitEvaluate = (id, part1, part2, part3) =>
  apiClient.post(`/sessions/${id}/evaluate`, { part1, part2, part3 })

export const getSession = (id) => apiClient.get(`/sessions/${id}`)
export const listSessions = () => apiClient.get('/sessions')
export const listSessionsJoined = () => apiClient.get('/sessions/joined')
