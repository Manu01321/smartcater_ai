import { useCallback, useEffect, useState } from 'react'
import { Calendar, CreditCard, MapPin, PlusCircle, Star, Truck } from 'lucide-react'
import { extractApiError } from '../../api/client'
import { bookingApi, menuApi, procurementApi, reportsApi, trackingApi } from '../../api/services'
import StatCard from '../../components/common/StatCard'
import StatusBadge from '../../components/common/StatusBadge'
import DashboardLayout from '../../components/layout/DashboardLayout'
import LiveEventMap from '../../components/maps/LiveEventMap'
import EventTimeline from '../../components/tracking/EventTimeline'
import { useWebSocket } from '../../hooks/useWebSocket'

const NAV_ITEMS = [
  { id: 'bookings', label: 'My Bookings & Tracking', icon: Calendar },
  { id: 'new-booking', label: 'Book a Function', icon: PlusCircle },
  { id: 'payments', label: 'Payments & History', icon: CreditCard },
]

const INITIAL_BOOKING_FORM = {
  function_name: '',
  function_category: 'WEDDING',
  event_date: '',
  start_time: '18:00',
  end_time: '22:00',
  expected_guest_count: 150,
  food_category: 'MIXED',
  special_food_requirements: '',
  additional_instructions: '',
  venue_name: '',
  address_line: '',
  city: '',
  latitude: '12.971600',
  longitude: '77.594600',
}

export default function ClientDashboard() {
  const [activeTab, setActiveTab] = useState('bookings')
  const [bookings, setBookings] = useState([])
  const [menus, setMenus] = useState([])
  const [payments, setPayments] = useState([])
  const [selectedBooking, setSelectedBooking] = useState(null)
  const [timeline, setTimeline] = useState([])
  const [mapContext, setMapContext] = useState({ venue: null, deliveries: [], authorized_chefs: [] })
  const [orders, setOrders] = useState([])
  const [form, setForm] = useState(INITIAL_BOOKING_FORM)
  const [selectedMenuIds, setSelectedMenuIds] = useState([])
  const [editingBookingId, setEditingBookingId] = useState(null)
  const [reviewForm, setReviewForm] = useState({ overall_rating: 5, head_chef_rating: 5, supplier_rating: 5, comment: '' })
  const [feedbackMsg, setFeedbackMsg] = useState({ type: '', text: '' })

  const loadData = useCallback(async () => {
    try {
      const [bRes, mRes, pRes] = await Promise.all([
        bookingApi.list(),
        menuApi.list(),
        reportsApi.listPayments(),
      ])
      const list = bRes.data.results || bRes.data || []
      setBookings(list)
      setMenus(mRes.data.results || mRes.data || [])
      setPayments(pRes.data.results || pRes.data || [])
      setSelectedBooking((prev) => (prev ? list.find((b) => b.id === prev.id) || list[0] || null : list[0] || null))
    } catch {
      // Handled gracefully in UI
    }
  }, [])

  useEffect(() => {
    loadData()
  }, [loadData])

  const loadBookingLiveState = useCallback(async (bookingId) => {
    if (!bookingId) return
    try {
      const [tRes, oRes] = await Promise.all([
        trackingApi.getTimeline(bookingId),
        procurementApi.listOrders({ booking_id: bookingId }),
      ])
      setTimeline(tRes.data.timeline || [])
      setMapContext(tRes.data.map_context || { venue: null, deliveries: [], authorized_chefs: [] })
      setOrders(oRes.data.results || oRes.data || [])
    } catch {
      // Ignore
    }
  }, [])

  useEffect(() => {
    if (selectedBooking?.id) {
      loadBookingLiveState(selectedBooking.id)
    }
  }, [selectedBooking?.id, loadBookingLiveState])

  useWebSocket(
    selectedBooking ? `/ws/bookings/${selectedBooking.id}/` : null,
    (msg) => {
      if (msg.type === 'stage_updated') {
        loadData()
        loadBookingLiveState(selectedBooking?.id)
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

  const handleBookingSubmit = async (e) => {
    e.preventDefault()
    setFeedbackMsg({ type: '', text: '' })
    const payload = {
      function_name: form.function_name,
      function_category: form.function_category,
      event_date: form.event_date,
      start_time: form.start_time.length === 5 ? `${form.start_time}:00` : form.start_time,
      end_time: form.end_time.length === 5 ? `${form.end_time}:00` : form.end_time,
      expected_guest_count: Number(form.expected_guest_count),
      food_category: form.food_category,
      special_food_requirements: form.special_food_requirements,
      additional_instructions: form.additional_instructions,
      location: {
        venue_name: form.venue_name,
        address_line: form.address_line,
        city: form.city,
        latitude: form.latitude,
        longitude: form.longitude,
      },
      menus: selectedMenuIds.map((id) => ({
        menu_item_id: id,
        servings_count: Number(form.expected_guest_count),
      })),
    }

    try {
      const { data } = editingBookingId
        ? await bookingApi.resubmit(editingBookingId, payload)
        : await bookingApi.create(payload)
      setFeedbackMsg({
        type: 'success',
        text: editingBookingId
          ? `Booking ${data.booking_reference} resubmitted for Caterer approval.`
          : `Booking ${data.booking_reference} submitted! Awaiting Caterer review.`,
      })
      setForm(INITIAL_BOOKING_FORM)
      setSelectedMenuIds([])
      setEditingBookingId(null)
      setSelectedBooking(data)
      setActiveTab('bookings')
      await loadData()
    } catch (err) {
      setFeedbackMsg({ type: 'error', text: extractApiError(err) })
    }
  }

  const startResubmit = (b) => {
    setEditingBookingId(b.id)
    setForm({
      function_name: b.function_name,
      function_category: b.function_category,
      event_date: b.event_date,
      start_time: b.start_time.slice(0, 5),
      end_time: b.end_time.slice(0, 5),
      expected_guest_count: b.expected_guest_count,
      food_category: b.food_category,
      special_food_requirements: b.special_food_requirements || '',
      additional_instructions: b.additional_instructions || '',
      venue_name: b.location?.venue_name || '',
      address_line: b.location?.address_line || '',
      city: b.location?.city || '',
      latitude: String(b.location?.latitude || '12.971600'),
      longitude: String(b.location?.longitude || '77.594600'),
    })
    setSelectedMenuIds((b.booking_menus || []).map((m) => m.menu_item))
    setActiveTab('new-booking')
  }

  const handleReviewSubmit = async (e) => {
    e.preventDefault()
    if (!selectedBooking) return
    try {
      await reportsApi.createReview({ booking: selectedBooking.id, ...reviewForm })
      setFeedbackMsg({ type: 'success', text: 'Thank you! Your event review has been submitted.' })
    } catch (err) {
      setFeedbackMsg({ type: 'error', text: extractApiError(err) })
    }
  }

  return (
    <DashboardLayout
      title="Client Event Portal"
      navItems={NAV_ITEMS}
      activeTab={activeTab}
      onSelectTab={setActiveTab}
    >
      {feedbackMsg.text && (
        <div
          className={`mb-4 p-3.5 rounded-xl border text-xs font-medium ${
            feedbackMsg.type === 'success'
              ? 'bg-emerald-50 border-emerald-200 text-emerald-800'
              : 'bg-rose-50 border-rose-200 text-rose-700'
          }`}
        >
          {feedbackMsg.text}
        </div>
      )}

      {activeTab === 'bookings' && (
        <div className="space-y-6">
          <div className="grid grid-cols-1 sm:grid-cols-3 gap-4">
            <StatCard title="Total Bookings" value={bookings.length} icon={Calendar} accent="indigo" />
            <StatCard
              title="Approved Events"
              value={bookings.filter((b) => b.status === 'APPROVED').length}
              icon={MapPin}
              accent="emerald"
            />
            <StatCard
              title="Completed Events"
              value={bookings.filter((b) => b.status === 'COMPLETED').length}
              icon={Star}
              accent="amber"
            />
          </div>

          <div className="grid grid-cols-1 lg:grid-cols-3 gap-6">
            {/* Bookings List */}
            <div className="bg-white border border-slate-200 rounded-xl p-4 space-y-3">
              <div className="flex items-center justify-between">
                <h2 className="text-sm font-semibold text-slate-900">Your Function Bookings</h2>
                <button
                  type="button"
                  onClick={() => setActiveTab('new-booking')}
                  className="text-xs font-semibold text-indigo-600 hover:text-indigo-700"
                >
                  + New
                </button>
              </div>
              {bookings.length === 0 ? (
                <p className="text-xs text-slate-500 py-6 text-center">No bookings yet. Create your first event.</p>
              ) : (
                bookings.map((b) => (
                  <div
                    key={b.id}
                    onClick={() => setSelectedBooking(b)}
                    className={`p-3.5 rounded-lg border cursor-pointer transition-colors ${
                      selectedBooking?.id === b.id
                        ? 'border-indigo-500 bg-indigo-50/40'
                        : 'border-slate-200 hover:bg-slate-50'
                    }`}
                  >
                    <div className="flex items-center justify-between gap-2">
                      <p className="text-sm font-semibold text-slate-900 truncate">{b.function_name}</p>
                      <StatusBadge status={b.status} />
                    </div>
                    <p className="text-xs text-slate-500 mt-1">
                      {b.booking_reference} · {b.event_date} · {b.expected_guest_count} guests
                    </p>
                    {b.status === 'MODIFICATION_REQUESTED' && (
                      <button
                        type="button"
                        onClick={(e) => {
                          e.stopPropagation()
                          startResubmit(b)
                        }}
                        className="mt-2 text-xs font-semibold text-orange-700 underline"
                      >
                        Edit & Resubmit
                      </button>
                    )}
                  </div>
                ))
              )}
            </div>

            {/* Selected Event Details + 11-Stage Timeline */}
            <div className="lg:col-span-2 space-y-6">
              {selectedBooking ? (
                <>
                  <div className="bg-white border border-slate-200 rounded-xl p-5">
                    <div className="flex flex-wrap items-start justify-between gap-3 pb-4 border-b border-slate-100">
                      <div>
                        <h3 className="text-base font-semibold text-slate-900">{selectedBooking.function_name}</h3>
                        <p className="text-xs text-slate-500 mt-0.5">
                          {selectedBooking.booking_reference} · {selectedBooking.location?.venue_name || selectedBooking.location?.city}
                        </p>
                      </div>
                      <StatusBadge status={selectedBooking.status} />
                    </div>

                    {selectedBooking.caterer_remarks && (
                      <div className="mt-3 p-3 rounded-lg bg-slate-50 border border-slate-200 text-xs text-slate-700">
                        <span className="font-semibold">Caterer Remarks:</span> {selectedBooking.caterer_remarks}
                      </div>
                    )}

                    <div className="grid grid-cols-1 sm:grid-cols-2 gap-4 mt-4 text-xs">
                      <div className="p-3 rounded-lg bg-slate-50 border border-slate-200">
                        <p className="font-semibold text-slate-800 mb-1">Assigned Head Chef</p>
                        {selectedBooking.assigned_head_chefs?.length ? (
                          selectedBooking.assigned_head_chefs.map((c, idx) => (
                            <p key={idx} className="text-slate-600">
                              {c.name} ({c.experience_years} yrs · ★ {c.average_rating})
                            </p>
                          ))
                        ) : (
                          <p className="text-slate-400">Pending Caterer assignment</p>
                        )}
                      </div>

                      <div className="p-3 rounded-lg bg-slate-50 border border-slate-200">
                        <p className="font-semibold text-slate-800 mb-1">Assigned Suppliers & Delivery</p>
                        {selectedBooking.assigned_suppliers?.length ? (
                          selectedBooking.assigned_suppliers.map((s, idx) => (
                            <p key={idx} className="text-slate-600">
                              {s.business_name} (★ {s.average_rating})
                            </p>
                          ))
                        ) : (
                          <p className="text-slate-400">Pending assignment</p>
                        )}
                        {orders.map((o) => (
                          <div key={o.id} className="mt-2 pt-2 border-t border-slate-200 flex items-center justify-between">
                            <span className="inline-flex items-center gap-1 text-slate-700">
                              <Truck className="w-3.5 h-3.5" /> {o.order_number}: {o.status}
                            </span>
                            {o.delivery_tracking?.current_latitude && (
                              <span className="text-emerald-700 font-medium">
                                GPS: {o.delivery_tracking.current_latitude}, {o.delivery_tracking.current_longitude}
                              </span>
                            )}
                          </div>
                        ))}
                      </div>
                    </div>
                  </div>

                  <div className="bg-white border border-slate-200 rounded-xl p-5 space-y-3">
                    <h4 className="text-sm font-semibold text-slate-900">Venue & Live Delivery Map</h4>
                    <LiveEventMap
                      venue={mapContext.venue || selectedBooking.location}
                      deliveries={mapContext.deliveries}
                      authorizedChefs={mapContext.authorized_chefs}
                    />
                  </div>

                  <div className="bg-white border border-slate-200 rounded-xl p-5">
                    <h4 className="text-sm font-semibold text-slate-900 mb-4">Live 11-Stage Event Progress</h4>
                    <EventTimeline timeline={timeline} />
                  </div>

                  {selectedBooking.status === 'COMPLETED' && (
                    <form onSubmit={handleReviewSubmit} className="bg-white border border-slate-200 rounded-xl p-5 space-y-3">
                      <h4 className="text-sm font-semibold text-slate-900">Submit Post-Event Feedback</h4>
                      <div className="grid grid-cols-3 gap-3">
                        {['overall_rating', 'head_chef_rating', 'supplier_rating'].map((field) => (
                          <div key={field}>
                            <label className="block text-xs text-slate-600 mb-1 capitalize">
                              {field.replaceAll('_', ' ')}
                            </label>
                            <input
                              type="number"
                              min={1}
                              max={5}
                              value={reviewForm[field]}
                              onChange={(e) => setReviewForm({ ...reviewForm, [field]: Number(e.target.value) })}
                              className="w-full px-3 py-1.5 rounded-lg border border-slate-300 text-sm"
                            />
                          </div>
                        ))}
                      </div>
                      <textarea
                        rows={2}
                        placeholder="Share your feedback on the catering service..."
                        value={reviewForm.comment}
                        onChange={(e) => setReviewForm({ ...reviewForm, comment: e.target.value })}
                        className="w-full px-3 py-2 rounded-lg border border-slate-300 text-sm"
                      />
                      <button
                        type="submit"
                        className="px-4 py-2 rounded-lg bg-indigo-600 hover:bg-indigo-700 text-white text-xs font-semibold"
                      >
                        Submit Review
                      </button>
                    </form>
                  )}
                </>
              ) : (
                <div className="bg-white border border-slate-200 rounded-xl p-10 text-center text-sm text-slate-500">
                  Select a booking to view its 11-stage timeline and team details.
                </div>
              )}
            </div>
          </div>
        </div>
      )}

      {activeTab === 'new-booking' && (
        <form onSubmit={handleBookingSubmit} className="bg-white border border-slate-200 rounded-xl p-6 space-y-5 max-w-4xl">
          <div className="flex items-center justify-between border-b border-slate-100 pb-3">
            <h2 className="text-base font-semibold text-slate-900">
              {editingBookingId ? 'Edit & Resubmit Function Booking' : 'New Function Booking Request'}
            </h2>
            {editingBookingId && (
              <button
                type="button"
                onClick={() => {
                  setEditingBookingId(null)
                  setForm(INITIAL_BOOKING_FORM)
                }}
                className="text-xs text-slate-500 hover:text-slate-800"
              >
                Cancel Edit
              </button>
            )}
          </div>

          <div className="grid grid-cols-1 sm:grid-cols-2 gap-4">
            <div>
              <label className="block text-xs font-medium text-slate-700 mb-1">Function Name</label>
              <input
                type="text"
                required
                value={form.function_name}
                onChange={(e) => setForm({ ...form, function_name: e.target.value })}
                placeholder="e.g., Sharma Wedding Reception"
                className="w-full px-3 py-2 rounded-lg border border-slate-300 text-sm"
              />
            </div>
            <div>
              <label className="block text-xs font-medium text-slate-700 mb-1">Function Category</label>
              <select
                value={form.function_category}
                onChange={(e) => setForm({ ...form, function_category: e.target.value })}
                className="w-full px-3 py-2 rounded-lg border border-slate-300 text-sm bg-white"
              >
                <option value="WEDDING">Wedding</option>
                <option value="CORPORATE">Corporate Event</option>
                <option value="BIRTHDAY">Birthday Party</option>
                <option value="CONFERENCE">Conference / Seminar</option>
                <option value="FESTIVAL">Festival / Community</option>
                <option value="PRIVATE_DINNER">Private Dinner</option>
                <option value="OTHER">Other</option>
              </select>
            </div>

            <div>
              <label className="block text-xs font-medium text-slate-700 mb-1">Event Date</label>
              <input
                type="date"
                required
                value={form.event_date}
                onChange={(e) => setForm({ ...form, event_date: e.target.value })}
                className="w-full px-3 py-2 rounded-lg border border-slate-300 text-sm"
              />
            </div>
            <div className="grid grid-cols-2 gap-2">
              <div>
                <label className="block text-xs font-medium text-slate-700 mb-1">Start Time</label>
                <input
                  type="time"
                  required
                  value={form.start_time}
                  onChange={(e) => setForm({ ...form, start_time: e.target.value })}
                  className="w-full px-3 py-2 rounded-lg border border-slate-300 text-sm"
                />
              </div>
              <div>
                <label className="block text-xs font-medium text-slate-700 mb-1">End Time</label>
                <input
                  type="time"
                  required
                  value={form.end_time}
                  onChange={(e) => setForm({ ...form, end_time: e.target.value })}
                  className="w-full px-3 py-2 rounded-lg border border-slate-300 text-sm"
                />
              </div>
            </div>

            <div>
              <label className="block text-xs font-medium text-slate-700 mb-1">Expected Guest Count</label>
              <input
                type="number"
                min={10}
                required
                value={form.expected_guest_count}
                onChange={(e) => setForm({ ...form, expected_guest_count: e.target.value })}
                className="w-full px-3 py-2 rounded-lg border border-slate-300 text-sm"
              />
            </div>
            <div>
              <label className="block text-xs font-medium text-slate-700 mb-1">Food Category</label>
              <select
                value={form.food_category}
                onChange={(e) => setForm({ ...form, food_category: e.target.value })}
                className="w-full px-3 py-2 rounded-lg border border-slate-300 text-sm bg-white"
              >
                <option value="VEG">Vegetarian</option>
                <option value="NON_VEG">Non-Vegetarian</option>
                <option value="VEGAN">Vegan</option>
                <option value="MIXED">Mixed (Veg & Non-Veg)</option>
              </select>
            </div>
          </div>

          <div className="grid grid-cols-1 sm:grid-cols-3 gap-4 pt-2 border-t border-slate-100">
            <div>
              <label className="block text-xs font-medium text-slate-700 mb-1">Venue Name</label>
              <input
                type="text"
                value={form.venue_name}
                onChange={(e) => setForm({ ...form, venue_name: e.target.value })}
                className="w-full px-3 py-2 rounded-lg border border-slate-300 text-sm"
              />
            </div>
            <div>
              <label className="block text-xs font-medium text-slate-700 mb-1">City</label>
              <input
                type="text"
                required
                value={form.city}
                onChange={(e) => setForm({ ...form, city: e.target.value })}
                className="w-full px-3 py-2 rounded-lg border border-slate-300 text-sm"
              />
            </div>
            <div className="grid grid-cols-2 gap-2">
              <div>
                <label className="block text-xs font-medium text-slate-700 mb-1">Latitude</label>
                <input
                  type="text"
                  required
                  value={form.latitude}
                  onChange={(e) => setForm({ ...form, latitude: e.target.value })}
                  className="w-full px-3 py-2 rounded-lg border border-slate-300 text-sm"
                />
              </div>
              <div>
                <label className="block text-xs font-medium text-slate-700 mb-1">Longitude</label>
                <input
                  type="text"
                  required
                  value={form.longitude}
                  onChange={(e) => setForm({ ...form, longitude: e.target.value })}
                  className="w-full px-3 py-2 rounded-lg border border-slate-300 text-sm"
                />
              </div>
            </div>
          </div>

          <div>
            <label className="block text-xs font-medium text-slate-700 mb-1">Full Function Address</label>
            <input
              type="text"
              required
              value={form.address_line}
              onChange={(e) => setForm({ ...form, address_line: e.target.value })}
              className="w-full px-3 py-2 rounded-lg border border-slate-300 text-sm"
            />
          </div>

          <div>
            <label className="block text-xs font-medium text-slate-700 mb-1.5">Pin Event Location on Map</label>
            <LiveEventMap
              venue={{
                venue_name: form.venue_name || 'Selected Venue',
                address_line: form.address_line,
                latitude: form.latitude,
                longitude: form.longitude,
              }}
              interactivePick
              heightClass="h-56"
              onPickLocation={({ latitude, longitude }) =>
                setForm((prev) => ({ ...prev, latitude, longitude }))
              }
            />
          </div>

          {menus.length > 0 && (
            <div>
              <label className="block text-xs font-medium text-slate-700 mb-2">Menu Selection</label>
              <div className="grid grid-cols-1 sm:grid-cols-2 gap-2">
                {menus.map((item) => {
                  const checked = selectedMenuIds.includes(item.id)
                  return (
                    <label
                      key={item.id}
                      className={`flex items-center justify-between p-2.5 rounded-lg border text-xs cursor-pointer ${
                        checked ? 'border-indigo-500 bg-indigo-50/40' : 'border-slate-200'
                      }`}
                    >
                      <span className="flex items-center gap-2">
                        <input
                          type="checkbox"
                          checked={checked}
                          onChange={() =>
                            setSelectedMenuIds((prev) =>
                              checked ? prev.filter((id) => id !== item.id) : [...prev, item.id]
                            )
                          }
                        />
                        <span className="font-medium text-slate-800">{item.name}</span>
                      </span>
                      <span className="text-slate-500">{item.food_type}</span>
                    </label>
                  )
                })}
              </div>
            </div>
          )}

          <div className="grid grid-cols-1 sm:grid-cols-2 gap-4">
            <div>
              <label className="block text-xs font-medium text-slate-700 mb-1">Special Food Requirements</label>
              <textarea
                rows={2}
                value={form.special_food_requirements}
                onChange={(e) => setForm({ ...form, special_food_requirements: e.target.value })}
                className="w-full px-3 py-2 rounded-lg border border-slate-300 text-sm"
              />
            </div>
            <div>
              <label className="block text-xs font-medium text-slate-700 mb-1">Additional Instructions</label>
              <textarea
                rows={2}
                value={form.additional_instructions}
                onChange={(e) => setForm({ ...form, additional_instructions: e.target.value })}
                className="w-full px-3 py-2 rounded-lg border border-slate-300 text-sm"
              />
            </div>
          </div>

          <button
            type="submit"
            className="px-5 py-2.5 rounded-lg bg-indigo-600 hover:bg-indigo-700 text-white text-sm font-semibold"
          >
            {editingBookingId ? 'Resubmit Booking' : 'Submit Booking Request'}
          </button>
        </form>
      )}

      {activeTab === 'payments' && (
        <div className="bg-white border border-slate-200 rounded-xl overflow-hidden">
          <div className="px-5 py-4 border-b border-slate-200">
            <h2 className="text-sm font-semibold text-slate-900">Your Payment Records</h2>
          </div>
          <div className="overflow-x-auto">
            <table className="w-full text-left text-xs">
              <thead className="bg-slate-50 text-slate-600 uppercase">
                <tr>
                  <th className="px-4 py-3">Booking</th>
                  <th className="px-4 py-3">Reference</th>
                  <th className="px-4 py-3">Type</th>
                  <th className="px-4 py-3">Amount</th>
                  <th className="px-4 py-3">Status</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-100">
                {payments.length === 0 ? (
                  <tr>
                    <td colSpan={5} className="px-4 py-6 text-center text-slate-500">
                      No payment records yet.
                    </td>
                  </tr>
                ) : (
                  payments.map((p) => (
                    <tr key={p.id}>
                      <td className="px-4 py-3 font-medium text-slate-900">{p.booking_reference}</td>
                      <td className="px-4 py-3 text-slate-600">{p.transaction_reference}</td>
                      <td className="px-4 py-3 text-slate-600">{p.payment_type}</td>
                      <td className="px-4 py-3 font-semibold text-slate-900">{p.amount}</td>
                      <td className="px-4 py-3">
                        <StatusBadge status={p.status} />
                      </td>
                    </tr>
                  ))
                )}
              </tbody>
            </table>
          </div>
        </div>
      )}
    </DashboardLayout>
  )
}
