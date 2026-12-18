import { useCallback, useEffect, useState } from 'react'
import {
  BrainCircuit,
  CalendarDays,
  CheckCircle,
  ClipboardList,
  DollarSign,
  Users,
  UtensilsCrossed,
} from 'lucide-react'
import { extractApiError } from '../../api/client'
import {
  bookingApi,
  menuApi,
  mlApi,
  procurementApi,
  profileApi,
  reportsApi,
  trackingApi,
  workforceApi,
} from '../../api/services'
import StatCard from '../../components/common/StatCard'
import StatusBadge from '../../components/common/StatusBadge'
import DashboardLayout from '../../components/layout/DashboardLayout'
import LiveEventMap from '../../components/maps/LiveEventMap'
import EventTimeline from '../../components/tracking/EventTimeline'
import { useWebSocket } from '../../hooks/useWebSocket'

const NAV_ITEMS = [
  { id: 'overview', label: 'Bookings & Approvals', icon: CalendarDays },
  { id: 'workforce', label: 'ML & Workforce Ops', icon: BrainCircuit },
  { id: 'menus', label: 'Menu Catalog', icon: UtensilsCrossed },
  { id: 'directory', label: 'Clients, Chefs & Suppliers', icon: Users },
  { id: 'finance', label: 'Finance & Audit Logs', icon: DollarSign },
]

export default function CatererDashboard() {
  const [activeTab, setActiveTab] = useState('overview')
  const [bookings, setBookings] = useState([])
  const [selectedBooking, setSelectedBooking] = useState(null)
  const [prediction, setPrediction] = useState(null)
  const [recommendations, setRecommendations] = useState({ head_chefs: [], suppliers: [] })
  const [ingredients, setIngredients] = useState([])
  const [timeline, setTimeline] = useState([])
  const [mapContext, setMapContext] = useState({ venue: null, deliveries: [], authorized_chefs: [] })
  const [mlMetrics, setMlMetrics] = useState(null)
  const [overrideForm, setOverrideForm] = useState({
    approved_head_chefs: 1,
    approved_assistant_chefs: 1,
    approved_kitchen_workers: 2,
    approved_serving_staff: 2,
  })
  const [paymentForm, setPaymentForm] = useState({
    amount: '25000.00',
    payment_type: 'ADVANCE',
    status: 'COMPLETED',
    transaction_reference: '',
  })
  const [chefAssignments, setChefAssignments] = useState([])
  const [supAssignments, setSupAssignments] = useState([])
  const [menus, setMenus] = useState([])
  const [directory, setDirectory] = useState({ clients: [], chefs: [], suppliers: [] })
  const [finance, setFinance] = useState(null)
  const [payments, setPayments] = useState([])
  const [auditLogs, setAuditLogs] = useState([])
  const [remarks, setRemarks] = useState('')
  const [menuForm, setMenuForm] = useState({
    name: '',
    category: 'Main Course',
    food_type: 'VEG',
    complexity_score: 3,
    base_cost_per_plate: '200.00',
  })
  const [msg, setMsg] = useState({ type: '', text: '' })

  const loadCore = useCallback(async () => {
    try {
      const [bRes, mRes, fRes, pRes, aRes] = await Promise.all([
        bookingApi.list(),
        menuApi.list(),
        reportsApi.financialSummary(),
        reportsApi.listPayments(),
        reportsApi.listAuditLogs(),
      ])
      const bList = bRes.data.results || bRes.data || []
      setBookings(bList)
      setMenus(mRes.data.results || mRes.data || [])
      setFinance(fRes.data)
      setPayments(pRes.data.results || pRes.data || [])
      setAuditLogs(aRes.data.results || aRes.data || [])
      setSelectedBooking((prev) => (prev ? bList.find((b) => b.id === prev.id) || bList[0] || null : bList[0] || null))
      mlApi.getMetrics().then((res) => setMlMetrics(res.data)).catch(() => {})
    } catch {
      // Handled gracefully
    }
  }, [])

  const loadDirectory = useCallback(async () => {
    try {
      const [cRes, hcRes, sRes] = await Promise.all([
        profileApi.listClients(),
        profileApi.listChefs(),
        profileApi.listSuppliers(),
      ])
      setDirectory({
        clients: cRes.data.results || cRes.data || [],
        chefs: hcRes.data.results || hcRes.data || [],
        suppliers: sRes.data.results || sRes.data || [],
      })
    } catch {
      // Ignore
    }
  }, [])

  const loadBookingOps = useCallback(async (booking) => {
    if (!booking) return
    try {
      const [tRes, caRes, saRes] = await Promise.all([
        trackingApi.getTimeline(booking.id),
        workforceApi.listChefAssignments({ booking_id: booking.id }),
        workforceApi.listSupplierAssignments({ booking_id: booking.id }),
      ])
      setTimeline(tRes.data.timeline || [])
      setMapContext(tRes.data.map_context || { venue: null, deliveries: [], authorized_chefs: [] })
      setChefAssignments(caRes.data.results || caRes.data || [])
      setSupAssignments(saRes.data.results || saRes.data || [])

      if (booking.status === 'APPROVED' || booking.status === 'COMPLETED') {
        const [mlRes, recRes, ingRes] = await Promise.allSettled([
          mlApi.getPrediction(booking.id),
          booking.status === 'APPROVED' ? workforceApi.getRecommendations(booking.id) : Promise.resolve({ data: { head_chefs: [], suppliers: [] } }),
          procurementApi.getBookingIngredients(booking.id),
        ])
        const predData = mlRes.status === 'fulfilled' ? mlRes.value.data : null
        setPrediction(predData)
        if (predData) {
          setOverrideForm({
            approved_head_chefs: predData.approved_head_chefs ?? predData.predicted_head_chefs,
            approved_assistant_chefs: predData.approved_assistant_chefs ?? predData.predicted_assistant_chefs,
            approved_kitchen_workers: predData.approved_kitchen_workers ?? predData.predicted_kitchen_workers,
            approved_serving_staff: predData.approved_serving_staff ?? predData.predicted_serving_staff,
          })
        }
        setRecommendations(recRes.status === 'fulfilled' ? recRes.value.data : { head_chefs: [], suppliers: [] })
        setIngredients(ingRes.status === 'fulfilled' ? ingRes.value.data.results || ingRes.value.data : [])
      } else {
        setPrediction(null)
        setRecommendations({ head_chefs: [], suppliers: [] })
        setIngredients([])
      }
    } catch {
      // Ignore
    }
  }, [])

  useWebSocket(
    selectedBooking ? `/ws/bookings/${selectedBooking.id}/` : null,
    (msg) => {
      if (msg.type === 'stage_updated') {
        loadCore()
        loadBookingOps(selectedBooking)
      } else if (msg.type === 'delivery_location_updated' && msg.payload) {
        setMapContext((prev) => {
          const rest = (prev.deliveries || []).filter((d) => d.order_id !== msg.payload.order_id)
          return { ...prev, deliveries: [...rest, msg.payload] }
        })
      } else if (msg.type === 'chef_location_updated' && msg.payload) {
        setMapContext((prev) => {
          const rest = (prev.authorized_chefs || []).filter((c) => c.assignment_id !== msg.payload.assignment_id)
          const next = msg.payload.is_location_sharing_enabled ? [...rest, msg.payload] : rest
          return { ...prev, authorized_chefs: next }
        })
      }
    },
    Boolean(selectedBooking)
  )

  useEffect(() => {
    loadCore()
    loadDirectory()
  }, [loadCore, loadDirectory])

  useEffect(() => {
    loadBookingOps(selectedBooking)
  }, [selectedBooking, loadBookingOps])

  const handleReviewBooking = async (bookingId, action) => {
    setMsg({ type: '', text: '' })
    try {
      const { data } = await bookingApi.review(bookingId, { action, remarks })
      setMsg({ type: 'success', text: `Booking ${data.booking_reference} updated to ${data.status}.` })
      setRemarks('')
      setSelectedBooking(data)
      await loadCore()
      await loadBookingOps(data)
    } catch (err) {
      setMsg({ type: 'error', text: extractApiError(err) })
    }
  }

  const handleAssignChef = async (candidate) => {
    if (!selectedBooking) return
    try {
      await workforceApi.assignChef({
        booking_id: selectedBooking.id,
        head_chef_id: candidate.head_chef_id,
        recommendation_score: candidate.score,
        recommendation_reason: candidate.reason,
      })
      setMsg({ type: 'success', text: `Dispatched assignment to ${candidate.full_name}.` })
      await loadBookingOps(selectedBooking)
    } catch (err) {
      setMsg({ type: 'error', text: extractApiError(err) })
    }
  }

  const handleAssignSupplier = async (candidate) => {
    if (!selectedBooking) return
    try {
      await workforceApi.assignSupplier({
        booking_id: selectedBooking.id,
        supplier_id: candidate.supplier_id,
        recommendation_score: candidate.score,
        recommendation_reason: candidate.reason,
      })
      setMsg({ type: 'success', text: `Dispatched supply request to ${candidate.business_name}.` })
      await loadBookingOps(selectedBooking)
    } catch (err) {
      setMsg({ type: 'error', text: extractApiError(err) })
    }
  }

  const handleCreateOrderForSupplier = async (supplierId) => {
    if (!selectedBooking || !ingredients.length) return
    try {
      const items = ingredients.map((ing) => ({
        ingredient_name: ing.ingredient_name,
        quantity: ing.approved_quantity || ing.predicted_quantity,
        unit: ing.unit,
        unit_price: '100.00',
      }))
      const { data } = await procurementApi.createOrder({
        booking_id: selectedBooking.id,
        supplier_id: supplierId,
        items_summary: items,
      })
      setMsg({ type: 'success', text: `Procurement order ${data.order_number} dispatched.` })
    } catch (err) {
      setMsg({ type: 'error', text: extractApiError(err) })
    }
  }

  const handleCompleteBooking = async () => {
    if (!selectedBooking) return
    try {
      await trackingApi.advanceStage(selectedBooking.id, {
        stage_number: 11,
        notes: 'Function marked completed by Caterer.',
      })
      setMsg({ type: 'success', text: `Booking ${selectedBooking.booking_reference} marked COMPLETED (Stage 11).` })
      await loadCore()
      await loadBookingOps({ ...selectedBooking, status: 'COMPLETED' })
    } catch (err) {
      setMsg({ type: 'error', text: extractApiError(err) })
    }
  }

  const handleApprovePrediction = async (e) => {
    e.preventDefault()
    if (!selectedBooking) return
    try {
      const { data } = await mlApi.approvePrediction(selectedBooking.id, overrideForm)
      setPrediction(data)
      setMsg({ type: 'success', text: 'Workforce staffing counts approved.' })
    } catch (err) {
      setMsg({ type: 'error', text: extractApiError(err) })
    }
  }

  const handleTrainModel = async () => {
    try {
      const { data } = await mlApi.trainModel(true)
      setMsg({ type: 'success', text: `ML model trained (${data.model_version}, R²=${data.overall_r2}).` })
      const mRes = await mlApi.getMetrics()
      setMlMetrics(mRes.data)
    } catch (err) {
      setMsg({ type: 'error', text: extractApiError(err) })
    }
  }

  const handleRecordPayment = async (e) => {
    e.preventDefault()
    if (!selectedBooking) return
    try {
      await reportsApi.createPayment({
        booking: selectedBooking.id,
        ...paymentForm,
        transaction_reference: paymentForm.transaction_reference || `TXN-${Date.now()}`,
      })
      setMsg({ type: 'success', text: 'Payment recorded successfully.' })
      setPaymentForm({ amount: '25000.00', payment_type: 'ADVANCE', status: 'COMPLETED', transaction_reference: '' })
      await loadCore()
    } catch (err) {
      setMsg({ type: 'error', text: extractApiError(err) })
    }
  }

  const handleAddMenu = async (e) => {
    e.preventDefault()
    try {
      await menuApi.create(menuForm)
      setMsg({ type: 'success', text: 'Menu item added to catalog.' })
      setMenuForm({ name: '', category: 'Main Course', food_type: 'VEG', complexity_score: 3, base_cost_per_plate: '200.00' })
      await loadCore()
    } catch (err) {
      setMsg({ type: 'error', text: extractApiError(err) })
    }
  }

  return (
    <DashboardLayout
      title="Caterer Operations Command Center"
      navItems={NAV_ITEMS}
      activeTab={activeTab}
      onSelectTab={setActiveTab}
    >
      {msg.text && (
        <div
          className={`mb-4 p-3.5 rounded-xl border text-xs font-medium ${
            msg.type === 'success'
              ? 'bg-emerald-50 border-emerald-200 text-emerald-800'
              : 'bg-rose-50 border-rose-200 text-rose-700'
          }`}
        >
          {msg.text}
        </div>
      )}

      {activeTab === 'overview' && (
        <div className="space-y-6">
          <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-4">
            <StatCard title="Total Bookings" value={bookings.length} icon={ClipboardList} accent="indigo" />
            <StatCard
              title="Pending Approval"
              value={bookings.filter((b) => b.status === 'PENDING').length}
              icon={CalendarDays}
              accent="amber"
            />
            <StatCard
              title="Revenue Collected"
              value={finance ? `₹${finance.total_revenue_collected}` : '—'}
              icon={DollarSign}
              accent="emerald"
            />
            <StatCard
              title="Est. Gross Margin"
              value={finance ? `₹${finance.estimated_gross_margin}` : '—'}
              icon={CheckCircle}
              accent="sky"
            />
          </div>

          <div className="grid grid-cols-1 lg:grid-cols-3 gap-6">
            <div className="bg-white border border-slate-200 rounded-xl p-4 space-y-2.5">
              <h2 className="text-sm font-semibold text-slate-900">All Client Bookings</h2>
              {bookings.map((b) => (
                <div
                  key={b.id}
                  onClick={() => setSelectedBooking(b)}
                  className={`p-3 rounded-lg border cursor-pointer ${
                    selectedBooking?.id === b.id ? 'border-indigo-500 bg-indigo-50/40' : 'border-slate-200 hover:bg-slate-50'
                  }`}
                >
                  <div className="flex items-center justify-between gap-2">
                    <p className="text-sm font-semibold text-slate-900 truncate">{b.function_name}</p>
                    <StatusBadge status={b.status} />
                  </div>
                  <p className="text-xs text-slate-500 mt-1">
                    {b.client_name} · {b.event_date} · {b.expected_guest_count} guests
                  </p>
                </div>
              ))}
            </div>

            <div className="lg:col-span-2 bg-white border border-slate-200 rounded-xl p-5 space-y-5">
              {selectedBooking ? (
                <>
                  <div className="flex flex-wrap items-start justify-between gap-3 border-b border-slate-100 pb-4">
                    <div>
                      <h3 className="text-base font-semibold text-slate-900">{selectedBooking.function_name}</h3>
                      <p className="text-xs text-slate-500 mt-0.5">
                        {selectedBooking.booking_reference} · Client: {selectedBooking.client_name} ({selectedBooking.client_email})
                      </p>
                    </div>
                    <StatusBadge status={selectedBooking.status} />
                  </div>

                  <div className="grid grid-cols-2 sm:grid-cols-4 gap-3 text-xs">
                    <div className="p-3 rounded-lg bg-slate-50 border border-slate-200">
                      <p className="text-slate-500">Event Date</p>
                      <p className="font-semibold text-slate-900 mt-0.5">{selectedBooking.event_date}</p>
                    </div>
                    <div className="p-3 rounded-lg bg-slate-50 border border-slate-200">
                      <p className="text-slate-500">Guests</p>
                      <p className="font-semibold text-slate-900 mt-0.5">{selectedBooking.expected_guest_count}</p>
                    </div>
                    <div className="p-3 rounded-lg bg-slate-50 border border-slate-200">
                      <p className="text-slate-500">Food Type</p>
                      <p className="font-semibold text-slate-900 mt-0.5">{selectedBooking.food_category}</p>
                    </div>
                    <div className="p-3 rounded-lg bg-slate-50 border border-slate-200">
                      <p className="text-slate-500">City</p>
                      <p className="font-semibold text-slate-900 mt-0.5">{selectedBooking.location?.city}</p>
                    </div>
                  </div>

                  {selectedBooking.status === 'PENDING' && (
                    <div className="p-4 rounded-xl bg-amber-50/50 border border-amber-200 space-y-3">
                      <p className="text-xs font-semibold text-amber-900">
                        Caterer Approval Gate (Approving triggers ML Workforce Prediction)
                      </p>
                      <input
                        type="text"
                        placeholder="Optional review remarks for client..."
                        value={remarks}
                        onChange={(e) => setRemarks(e.target.value)}
                        className="w-full px-3 py-2 rounded-lg border border-slate-300 bg-white text-sm"
                      />
                      <div className="flex flex-wrap gap-2">
                        <button
                          type="button"
                          onClick={() => handleReviewBooking(selectedBooking.id, 'APPROVE')}
                          className="px-4 py-2 rounded-lg bg-emerald-600 hover:bg-emerald-700 text-white text-xs font-semibold"
                        >
                          Approve & Run ML
                        </button>
                        <button
                          type="button"
                          onClick={() => handleReviewBooking(selectedBooking.id, 'REQUEST_MODIFICATION')}
                          className="px-4 py-2 rounded-lg bg-amber-600 hover:bg-amber-700 text-white text-xs font-semibold"
                        >
                          Request Modifications
                        </button>
                        <button
                          type="button"
                          onClick={() => handleReviewBooking(selectedBooking.id, 'REJECT')}
                          className="px-4 py-2 rounded-lg bg-rose-600 hover:bg-rose-700 text-white text-xs font-semibold"
                        >
                          Reject
                        </button>
                      </div>
                    </div>
                  )}

                  {selectedBooking.status === 'APPROVED' && (
                    <div className="flex flex-wrap gap-2">
                      <button
                        type="button"
                        onClick={() => setActiveTab('workforce')}
                        className="px-4 py-2 rounded-lg bg-indigo-600 hover:bg-indigo-700 text-white text-xs font-semibold"
                      >
                        Open ML & Workforce Allocation
                      </button>
                      <button
                        type="button"
                        onClick={handleCompleteBooking}
                        className="px-4 py-2 rounded-lg border border-emerald-300 bg-emerald-50 hover:bg-emerald-100 text-emerald-800 text-xs font-semibold"
                      >
                        Mark Stage 11 Completed
                      </button>
                    </div>
                  )}

                  <div>
                    <h4 className="text-sm font-semibold text-slate-900 mb-3">Venue & Live Delivery Map</h4>
                    <LiveEventMap
                      venue={mapContext.venue || selectedBooking.location}
                      deliveries={mapContext.deliveries}
                      authorizedChefs={mapContext.authorized_chefs}
                      heightClass="h-64"
                    />
                  </div>

                  <div>
                    <h4 className="text-sm font-semibold text-slate-900 mb-3">Event Progress Timeline</h4>
                    <EventTimeline timeline={timeline} />
                  </div>
                </>
              ) : (
                <p className="text-sm text-slate-500">Select a booking to review.</p>
              )}
            </div>
          </div>
        </div>
      )}

      {activeTab === 'workforce' && (
        <div className="space-y-6">
          <div className="bg-white border border-slate-200 rounded-xl p-4 flex flex-wrap items-center justify-between gap-3">
            <div>
              <h2 className="text-sm font-semibold text-slate-900">
                ML Prediction & Allocation: {selectedBooking ? selectedBooking.function_name : 'None Selected'}
              </h2>
              <p className="text-xs text-slate-500">Select an approved booking to inspect predictions and assign candidates.</p>
            </div>
            <select
              value={selectedBooking?.id || ''}
              onChange={(e) => {
                const found = bookings.find((b) => b.id === e.target.value)
                if (found) setSelectedBooking(found)
              }}
              className="px-3 py-2 rounded-lg border border-slate-300 text-sm bg-white"
            >
              {bookings.map((b) => (
                <option key={b.id} value={b.id}>
                  {b.booking_reference} — {b.function_name} ({b.status})
                </option>
              ))}
            </select>
          </div>

          {prediction ? (
            <div className="bg-white border border-slate-200 rounded-xl p-5 space-y-4">
              <div className="flex items-center justify-between">
                <h3 className="text-sm font-semibold text-slate-900">
                  ML Workforce Recommendation ({prediction.prediction_source})
                </h3>
                <span className="text-xs font-medium text-indigo-600">
                  Confidence: {(Number(prediction.confidence_score) * 100).toFixed(0)}%
                </span>
              </div>
              <div className="grid grid-cols-2 sm:grid-cols-4 gap-3">
                <StatCard title="Head Chefs" value={prediction.approved_head_chefs ?? prediction.predicted_head_chefs} />
                <StatCard title="Assistant Chefs" value={prediction.approved_assistant_chefs ?? prediction.predicted_assistant_chefs} />
                <StatCard title="Kitchen Workers" value={prediction.approved_kitchen_workers ?? prediction.predicted_kitchen_workers} />
                <StatCard title="Serving Staff" value={prediction.approved_serving_staff ?? prediction.predicted_serving_staff} />
              </div>
              <div className="p-3.5 rounded-lg bg-slate-50 border border-slate-200 text-xs space-y-1">
                <p className="font-semibold text-slate-800">{prediction.explanation?.method}</p>
                {(prediction.explanation?.factors || []).map((f, i) => (
                  <p key={i} className="text-slate-600">• {f}</p>
                ))}
              </div>

              <form onSubmit={handleApprovePrediction} className="pt-3 border-t border-slate-100 space-y-3">
                <p className="text-xs font-semibold text-slate-800">Approve or Adjust Final Workforce Allocation</p>
                <div className="grid grid-cols-2 sm:grid-cols-4 gap-3">
                  {[
                    ['approved_head_chefs', 'Head Chefs'],
                    ['approved_assistant_chefs', 'Asst. Chefs'],
                    ['approved_kitchen_workers', 'Kitchen Workers'],
                    ['approved_serving_staff', 'Serving Staff'],
                  ].map(([key, label]) => (
                    <div key={key}>
                      <label className="block text-[11px] text-slate-600 mb-1">{label}</label>
                      <input
                        type="number"
                        min={0}
                        value={overrideForm[key]}
                        onChange={(e) => setOverrideForm({ ...overrideForm, [key]: Number(e.target.value) })}
                        className="w-full px-2.5 py-1.5 rounded-lg border border-slate-300 text-sm"
                      />
                    </div>
                  ))}
                </div>
                <button
                  type="submit"
                  className="px-4 py-2 rounded-lg bg-indigo-600 hover:bg-indigo-700 text-white text-xs font-semibold"
                >
                  Confirm Workforce Counts
                </button>
              </form>
            </div>
          ) : (
            <div className="bg-white border border-slate-200 rounded-xl p-6 text-xs text-slate-500">
              Approve the booking first to generate ML workforce & ingredient predictions.
            </div>
          )}

          {mlMetrics && (
            <div className="bg-white border border-slate-200 rounded-xl p-5 flex flex-wrap items-center justify-between gap-4">
              <div className="text-xs space-y-1">
                <p className="font-semibold text-slate-900">
                  ML Engine Status: {mlMetrics.active_mode} ({mlMetrics.model_trained ? 'Trained Model Active' : 'Rule Baseline Active'})
                </p>
                <p className="text-slate-500">
                  Verified DB Events: {mlMetrics.real_verified_events}/{mlMetrics.min_real_events_for_auto_training}
                  {mlMetrics.metadata ? ` · MAE: ${mlMetrics.metadata.overall_mae} · R²: ${mlMetrics.metadata.overall_r2}` : ''}
                </p>
              </div>
              <button
                type="button"
                onClick={handleTrainModel}
                className="px-4 py-2 rounded-lg border border-indigo-200 bg-indigo-50 hover:bg-indigo-100 text-indigo-700 text-xs font-semibold"
              >
                Train / Refresh ML Model
              </button>
            </div>
          )}

          <div className="grid grid-cols-1 lg:grid-cols-2 gap-6">
            {/* Ranked Head Chefs */}
            <div className="bg-white border border-slate-200 rounded-xl p-5 space-y-3">
              <h3 className="text-sm font-semibold text-slate-900">Recommended Head Chefs</h3>
              {recommendations.head_chefs?.length ? (
                recommendations.head_chefs.map((c) => (
                  <div key={c.head_chef_id} className="p-3 rounded-lg border border-slate-200 flex items-center justify-between gap-3">
                    <div>
                      <p className="text-sm font-semibold text-slate-900">{c.full_name}</p>
                      <p className="text-xs text-slate-500">
                        Score: {c.score} · {c.experience_years}y exp · Cap {c.max_guest_capacity} · ★ {c.average_rating}
                      </p>
                    </div>
                    <button
                      type="button"
                      onClick={() => handleAssignChef(c)}
                      className="px-3 py-1.5 rounded-lg bg-indigo-600 hover:bg-indigo-700 text-white text-xs font-semibold"
                    >
                      Assign
                    </button>
                  </div>
                ))
              ) : (
                <p className="text-xs text-slate-500">No unassigned recommendations available.</p>
              )}

              {chefAssignments.length > 0 && (
                <div className="pt-3 border-t border-slate-100 space-y-2">
                  <p className="text-xs font-semibold text-slate-700">Dispatched Chef Assignments</p>
                  {chefAssignments.map((a) => (
                    <div key={a.id} className="flex items-center justify-between text-xs p-2 bg-slate-50 rounded">
                      <span>{a.head_chef_name}</span>
                      <StatusBadge status={a.status} />
                    </div>
                  ))}
                </div>
              )}
            </div>

            {/* Ranked Suppliers */}
            <div className="bg-white border border-slate-200 rounded-xl p-5 space-y-3">
              <h3 className="text-sm font-semibold text-slate-900">Recommended Suppliers</h3>
              {recommendations.suppliers?.length ? (
                recommendations.suppliers.map((s) => (
                  <div key={s.supplier_id} className="p-3 rounded-lg border border-slate-200 flex items-center justify-between gap-3">
                    <div>
                      <p className="text-sm font-semibold text-slate-900">{s.business_name}</p>
                      <p className="text-xs text-slate-500">
                        Score: {s.score} · Stock match {(s.stock_match_ratio * 100).toFixed(0)}% · ★ {s.average_rating}
                      </p>
                    </div>
                    <button
                      type="button"
                      onClick={() => handleAssignSupplier(s)}
                      className="px-3 py-1.5 rounded-lg bg-indigo-600 hover:bg-indigo-700 text-white text-xs font-semibold"
                    >
                      Assign
                    </button>
                  </div>
                ))
              ) : (
                <p className="text-xs text-slate-500">No unassigned supplier recommendations available.</p>
              )}

              {supAssignments.length > 0 && (
                <div className="pt-3 border-t border-slate-100 space-y-2">
                  <p className="text-xs font-semibold text-slate-700">Dispatched Supplier Assignments</p>
                  {supAssignments.map((a) => (
                    <div key={a.id} className="flex items-center justify-between text-xs p-2 bg-slate-50 rounded gap-2">
                      <span>{a.supplier_name}</span>
                      <div className="flex items-center gap-2">
                        <StatusBadge status={a.status} />
                        {a.status === 'ACCEPTED' && (
                          <button
                            type="button"
                            onClick={() => handleCreateOrderForSupplier(a.supplier)}
                            className="px-2 py-1 rounded bg-emerald-600 text-white text-[11px] font-semibold"
                          >
                            Send Order
                          </button>
                        )}
                      </div>
                    </div>
                  ))}
                </div>
              )}
            </div>
          </div>
        </div>
      )}

      {activeTab === 'menus' && (
        <div className="grid grid-cols-1 lg:grid-cols-3 gap-6">
          <form onSubmit={handleAddMenu} className="bg-white border border-slate-200 rounded-xl p-5 space-y-3 h-fit">
            <h2 className="text-sm font-semibold text-slate-900">Add Menu Item</h2>
            <input
              type="text"
              required
              placeholder="Dish Name"
              value={menuForm.name}
              onChange={(e) => setMenuForm({ ...menuForm, name: e.target.value })}
              className="w-full px-3 py-2 rounded-lg border border-slate-300 text-sm"
            />
            <input
              type="text"
              required
              placeholder="Category"
              value={menuForm.category}
              onChange={(e) => setMenuForm({ ...menuForm, category: e.target.value })}
              className="w-full px-3 py-2 rounded-lg border border-slate-300 text-sm"
            />
            <select
              value={menuForm.food_type}
              onChange={(e) => setMenuForm({ ...menuForm, food_type: e.target.value })}
              className="w-full px-3 py-2 rounded-lg border border-slate-300 text-sm bg-white"
            >
              <option value="VEG">VEG</option>
              <option value="NON_VEG">NON_VEG</option>
              <option value="VEGAN">VEGAN</option>
              <option value="MIXED">MIXED</option>
            </select>
            <div className="grid grid-cols-2 gap-2">
              <input
                type="number"
                min={1}
                max={5}
                value={menuForm.complexity_score}
                onChange={(e) => setMenuForm({ ...menuForm, complexity_score: Number(e.target.value) })}
                className="w-full px-3 py-2 rounded-lg border border-slate-300 text-sm"
              />
              <input
                type="text"
                value={menuForm.base_cost_per_plate}
                onChange={(e) => setMenuForm({ ...menuForm, base_cost_per_plate: e.target.value })}
                className="w-full px-3 py-2 rounded-lg border border-slate-300 text-sm"
              />
            </div>
            <button type="submit" className="w-full py-2 rounded-lg bg-indigo-600 text-white text-xs font-semibold">
              Add Dish
            </button>
          </form>

          <div className="lg:col-span-2 bg-white border border-slate-200 rounded-xl overflow-hidden">
            <table className="w-full text-left text-xs">
              <thead className="bg-slate-50 text-slate-600 uppercase">
                <tr>
                  <th className="px-4 py-3">Dish</th>
                  <th className="px-4 py-3">Category</th>
                  <th className="px-4 py-3">Type</th>
                  <th className="px-4 py-3">Complexity</th>
                  <th className="px-4 py-3">Cost/Plate</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-100">
                {menus.map((m) => (
                  <tr key={m.id}>
                    <td className="px-4 py-3 font-medium text-slate-900">{m.name}</td>
                    <td className="px-4 py-3 text-slate-600">{m.category}</td>
                    <td className="px-4 py-3 text-slate-600">{m.food_type}</td>
                    <td className="px-4 py-3 text-slate-600">{m.complexity_score}/5</td>
                    <td className="px-4 py-3 font-semibold text-slate-900">₹{m.base_cost_per_plate}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </div>
      )}

      {activeTab === 'directory' && (
        <div className="grid grid-cols-1 lg:grid-cols-3 gap-6">
          <div className="bg-white border border-slate-200 rounded-xl p-4 space-y-2">
            <h3 className="text-sm font-semibold text-slate-900">Clients ({directory.clients.length})</h3>
            {directory.clients.map((c) => (
              <div key={c.id} className="p-2.5 rounded border border-slate-100 text-xs">
                <p className="font-semibold text-slate-900">{c.user?.full_name}</p>
                <p className="text-slate-500">{c.user?.email} · {c.city || '—'}</p>
              </div>
            ))}
          </div>
          <div className="bg-white border border-slate-200 rounded-xl p-4 space-y-2">
            <h3 className="text-sm font-semibold text-slate-900">Head Chefs ({directory.chefs.length})</h3>
            {directory.chefs.map((c) => (
              <div key={c.id} className="p-2.5 rounded border border-slate-100 text-xs">
                <p className="font-semibold text-slate-900">{c.user?.full_name}</p>
                <p className="text-slate-500">
                  {c.experience_years}y exp · Cap {c.max_guest_capacity} · ★ {c.average_rating}
                </p>
              </div>
            ))}
          </div>
          <div className="bg-white border border-slate-200 rounded-xl p-4 space-y-2">
            <h3 className="text-sm font-semibold text-slate-900">Suppliers ({directory.suppliers.length})</h3>
            {directory.suppliers.map((s) => (
              <div key={s.id} className="p-2.5 rounded border border-slate-100 text-xs">
                <p className="font-semibold text-slate-900">{s.business_name}</p>
                <p className="text-slate-500">
                  Cap {s.daily_delivery_capacity}/day · ★ {s.average_rating}
                </p>
              </div>
            ))}
          </div>
        </div>
      )}

      {activeTab === 'finance' && (
        <div className="space-y-6">
          {finance && (
            <div className="grid grid-cols-1 sm:grid-cols-4 gap-4">
              <StatCard title="Collected Revenue" value={`₹${finance.total_revenue_collected}`} accent="emerald" />
              <StatCard title="Pending Payments" value={`₹${finance.pending_payments}`} accent="amber" />
              <StatCard title="Procurement Spend" value={`₹${finance.total_procurement_cost}`} accent="sky" />
              <StatCard title="Gross Margin" value={`₹${finance.estimated_gross_margin}`} accent="indigo" />
            </div>
          )}

          <div className="grid grid-cols-1 lg:grid-cols-2 gap-6">
            <div className="bg-white border border-slate-200 rounded-xl overflow-hidden">
              <div className="px-4 py-3 border-b border-slate-200 text-sm font-semibold text-slate-900">
                Payments Ledger
              </div>
              {selectedBooking && (
                <form onSubmit={handleRecordPayment} className="p-3.5 border-b border-slate-100 bg-slate-50 flex flex-wrap gap-2 items-center text-xs">
                  <span className="font-medium text-slate-700">Add for {selectedBooking.booking_reference}:</span>
                  <input
                    type="text"
                    required
                    value={paymentForm.amount}
                    onChange={(e) => setPaymentForm({ ...paymentForm, amount: e.target.value })}
                    className="w-24 px-2 py-1 rounded border border-slate-300 bg-white"
                    placeholder="Amount"
                  />
                  <select
                    value={paymentForm.payment_type}
                    onChange={(e) => setPaymentForm({ ...paymentForm, payment_type: e.target.value })}
                    className="px-2 py-1 rounded border border-slate-300 bg-white"
                  >
                    <option value="ADVANCE">ADVANCE</option>
                    <option value="FINAL">FINAL</option>
                  </select>
                  <button type="submit" className="px-3 py-1 rounded bg-indigo-600 text-white font-semibold">
                    Record
                  </button>
                </form>
              )}
              <div className="divide-y divide-slate-100 text-xs">
                {payments.map((p) => (
                  <div key={p.id} className="p-3.5 flex items-center justify-between">
                    <div>
                      <p className="font-semibold text-slate-900">{p.booking_reference} · ₹{p.amount}</p>
                      <p className="text-slate-500">{p.transaction_reference}</p>
                    </div>
                    <StatusBadge status={p.status} />
                  </div>
                ))}
              </div>
            </div>

            <div className="bg-white border border-slate-200 rounded-xl overflow-hidden">
              <div className="px-4 py-3 border-b border-slate-200 text-sm font-semibold text-slate-900">
                Immutable Audit Logs
              </div>
              <div className="divide-y divide-slate-100 text-xs max-h-96 overflow-y-auto">
                {auditLogs.map((log) => (
                  <div key={log.id} className="p-3">
                    <div className="flex items-center justify-between">
                      <span className="font-semibold text-slate-900">{log.action}</span>
                      <span className="text-slate-400">{new Date(log.created_at).toLocaleString()}</span>
                    </div>
                    <p className="text-slate-500 mt-0.5">
                      {log.actor_email || 'System'} → {log.target_model}
                    </p>
                  </div>
                ))}
              </div>
            </div>
          </div>
        </div>
      )}
    </DashboardLayout>
  )
}
