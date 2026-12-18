import apiClient from './client'

export const authApi = {
  login: (payload) => apiClient.post('/auth/login/', payload),
  register: (payload) => apiClient.post('/auth/register/', payload),
  logout: (refresh) => apiClient.post('/auth/logout/', { refresh }),
  me: () => apiClient.get('/auth/me/'),
}

export const profileApi = {
  getClient: () => apiClient.get('/profiles/client/'),
  updateClient: (payload) => apiClient.patch('/profiles/client/', payload),
  getCaterer: () => apiClient.get('/profiles/caterer/'),
  updateCaterer: (payload) => apiClient.patch('/profiles/caterer/', payload),
  getChef: () => apiClient.get('/profiles/head-chef/'),
  updateChef: (payload) => apiClient.patch('/profiles/head-chef/', payload),
  getSupplier: () => apiClient.get('/profiles/supplier/'),
  updateSupplier: (payload) => apiClient.patch('/profiles/supplier/', payload),
  listClients: () => apiClient.get('/profiles/directory/clients/'),
  listChefs: () => apiClient.get('/profiles/directory/head-chefs/'),
  listSuppliers: () => apiClient.get('/profiles/directory/suppliers/'),
}

export const menuApi = {
  list: () => apiClient.get('/menus/items/'),
  create: (payload) => apiClient.post('/menus/items/', payload),
}

export const bookingApi = {
  list: (params) => apiClient.get('/bookings/', { params }),
  get: (id) => apiClient.get(`/bookings/${id}/`),
  create: (payload) => apiClient.post('/bookings/', payload),
  review: (id, payload) => apiClient.post(`/bookings/${id}/review/`, payload),
  resubmit: (id, payload) => apiClient.put(`/bookings/${id}/resubmit/`, payload),
}

export const mlApi = {
  getPrediction: (bookingId) => apiClient.get(`/ml/bookings/${bookingId}/prediction/`),
  predict: (bookingId) => apiClient.post(`/ml/bookings/${bookingId}/predict/`),
  approvePrediction: (bookingId, payload) =>
    apiClient.post(`/ml/bookings/${bookingId}/prediction/approve/`, payload),
  recordActuals: (bookingId, payload) =>
    apiClient.post(`/ml/bookings/${bookingId}/actuals/`, payload),
  getMetrics: () => apiClient.get('/ml/metrics/'),
  trainModel: (allowBootstrap = true) =>
    apiClient.post('/ml/train/', { allow_bootstrap: allowBootstrap }),
}

export const workforceApi = {
  getRecommendations: (bookingId) => apiClient.get(`/workforce/bookings/${bookingId}/recommendations/`),
  listChefAssignments: (params) => apiClient.get('/workforce/assignments/chef/', { params }),
  assignChef: (payload) => apiClient.post('/workforce/assignments/chef/', payload),
  respondChef: (id, payload) => apiClient.post(`/workforce/assignments/chef/${id}/respond/`, payload),
  updateChefLocation: (id, payload) => apiClient.post(`/workforce/assignments/chef/${id}/location/`, payload),
  listSupplierAssignments: (params) => apiClient.get('/workforce/assignments/supplier/', { params }),
  assignSupplier: (payload) => apiClient.post('/workforce/assignments/supplier/', payload),
  respondSupplier: (id, payload) =>
    apiClient.post(`/workforce/assignments/supplier/${id}/respond/`, payload),
}

export const procurementApi = {
  listInventory: () => apiClient.get('/procurement/inventory/'),
  createInventory: (payload) => apiClient.post('/procurement/inventory/', payload),
  updateInventory: (id, payload) => apiClient.patch(`/procurement/inventory/${id}/`, payload),
  getBookingIngredients: (bookingId) => apiClient.get(`/procurement/bookings/${bookingId}/ingredients/`),
  listOrders: (params) => apiClient.get('/procurement/orders/', { params }),
  createOrder: (payload) => apiClient.post('/procurement/orders/', payload),
  updateOrderStatus: (id, payload) => apiClient.post(`/procurement/orders/${id}/status/`, payload),
  updateOrderLocation: (id, payload) => apiClient.post(`/procurement/orders/${id}/location/`, payload),
}

export const trackingApi = {
  getTimeline: (bookingId) => apiClient.get(`/tracking/bookings/${bookingId}/progress/`),
  advanceStage: (bookingId, payload) =>
    apiClient.post(`/tracking/bookings/${bookingId}/advance-stage/`, payload),
}

export const notificationApi = {
  list: (params) => apiClient.get('/notifications/', { params }),
  markRead: (id) => apiClient.post(`/notifications/${id}/read/`),
  markAllRead: () => apiClient.post('/notifications/read-all/'),
}

export const reportsApi = {
  listPayments: () => apiClient.get('/reports/payments/'),
  createPayment: (payload) => apiClient.post('/reports/payments/', payload),
  financialSummary: () => apiClient.get('/reports/financial-summary/'),
  listReviews: () => apiClient.get('/reports/reviews/'),
  createReview: (payload) => apiClient.post('/reports/reviews/', payload),
  listAuditLogs: () => apiClient.get('/reports/audit-logs/'),
}
