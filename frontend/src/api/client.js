import axios from 'axios'

const API_BASE_URL = import.meta.env.VITE_API_BASE_URL || 'http://127.0.0.1:8000/api/v1'

export const tokenStorage = {
  getAccess: () => localStorage.getItem('sc_access_token'),
  getRefresh: () => localStorage.getItem('sc_refresh_token'),
  setTokens: (access, refresh) => {
    if (access) localStorage.setItem('sc_access_token', access)
    if (refresh) localStorage.setItem('sc_refresh_token', refresh)
  },
  clear: () => {
    localStorage.removeItem('sc_access_token')
    localStorage.removeItem('sc_refresh_token')
    localStorage.removeItem('sc_user')
  },
}

const apiClient = axios.create({
  baseURL: API_BASE_URL,
  headers: {
    'Content-Type': 'application/json',
  },
})

apiClient.interceptors.request.use((config) => {
  const token = tokenStorage.getAccess()
  if (token) {
    config.headers.Authorization = `Bearer ${token}`
  }
  return config
})

let refreshPromise = null

apiClient.interceptors.response.use(
  (response) => response,
  async (error) => {
    const originalRequest = error.config
    if (error.response?.status === 401 && !originalRequest._retry) {
      const refresh = tokenStorage.getRefresh()
      if (!refresh) {
        tokenStorage.clear()
        return Promise.reject(error)
      }

      originalRequest._retry = true
      try {
        if (!refreshPromise) {
          refreshPromise = axios
            .post(`${API_BASE_URL}/auth/token/refresh/`, { refresh })
            .finally(() => {
              refreshPromise = null
            })
        }
        const { data } = await refreshPromise
        tokenStorage.setTokens(data.access, data.refresh || refresh)
        originalRequest.headers.Authorization = `Bearer ${data.access}`
        return apiClient(originalRequest)
      } catch (refreshError) {
        tokenStorage.clear()
        return Promise.reject(refreshError)
      }
    }
    return Promise.reject(error)
  }
)

export function extractApiError(error, fallback = 'Something went wrong. Please try again.') {
  if (!error?.response) {
    return `Cannot reach the backend server (${API_BASE_URL}). Please start Django with USE_SQLITE="True" or PostgreSQL running.`
  }
  if (error.response.status >= 500) {
    return 'Backend server error (500). Check the Django terminal (verify database connection / migrations).'
  }
  const errData = error.response.data
  if (errData?.error?.details && typeof errData.error.details === 'object') {
    const details = errData.error.details
    if (details.detail) return String(details.detail)
    const firstKey = Object.keys(details)[0]
    const firstVal = details[firstKey]
    if (Array.isArray(firstVal) && firstVal.length) return `${firstKey}: ${firstVal[0]}`
    if (firstVal) return `${firstKey}: ${firstVal}`
  }
  if (errData?.error?.message) return errData.error.message
  if (errData?.detail) return errData.detail
  if (typeof errData === 'object' && errData !== null) {
    const firstKey = Object.keys(errData)[0]
    const firstVal = errData[firstKey]
    if (Array.isArray(firstVal) && firstVal.length) return `${firstKey}: ${firstVal[0]}`
  }
  return fallback
}

export default apiClient
