import { useCallback, useEffect, useState } from 'react'
import { Boxes, ClipboardList, Truck, UserCog } from 'lucide-react'
import { extractApiError } from '../../api/client'
import { procurementApi, profileApi, workforceApi } from '../../api/services'
import StatCard from '../../components/common/StatCard'
import StatusBadge from '../../components/common/StatusBadge'
import DashboardLayout from '../../components/layout/DashboardLayout'

const NAV_ITEMS = [
  { id: 'orders', label: 'Requests & Deliveries', icon: Truck },
  { id: 'inventory', label: 'Stock Inventory', icon: Boxes },
  { id: 'profile', label: 'Supplier Profile', icon: UserCog },
]

export default function SupplierDashboard() {
  const [activeTab, setActiveTab] = useState('orders')
  const [assignments, setAssignments] = useState([])
  const [orders, setOrders] = useState([])
  const [inventory, setInventory] = useState([])
  const [profile, setProfile] = useState(null)
  const [invForm, setInvForm] = useState({
    ingredient_name: '',
    category: 'Grains',
    available_quantity: '100.00',
    unit: 'kg',
    unit_price: '100.00',
  })
  const [gpsCoords, setGpsCoords] = useState({ lat: '12.968000', lng: '77.590000' })
  const [msg, setMsg] = useState({ type: '', text: '' })

  const loadData = useCallback(async () => {
    try {
      const [aRes, oRes, iRes, pRes] = await Promise.all([
        workforceApi.listSupplierAssignments(),
        procurementApi.listOrders(),
        procurementApi.listInventory(),
        profileApi.getSupplier(),
      ])
      setAssignments(aRes.data.results || aRes.data || [])
      setOrders(oRes.data.results || oRes.data || [])
      setInventory(iRes.data.results || iRes.data || [])
      setProfile(pRes.data)
    } catch {
      // Handled gracefully
    }
  }, [])

  useEffect(() => {
    loadData()
  }, [loadData])

  const handleAssignmentDecision = async (id, decision) => {
    try {
      await workforceApi.respondSupplier(id, { decision })
      setMsg({ type: 'success', text: `Supply request ${decision.toLowerCase()}ed.` })
      await loadData()
    } catch (err) {
      setMsg({ type: 'error', text: extractApiError(err) })
    }
  }

  const handleOrderStatus = async (orderId, newStatus) => {
    try {
      await procurementApi.updateOrderStatus(orderId, { status: newStatus })
      setMsg({ type: 'success', text: `Order moved to ${newStatus}.` })
      await loadData()
    } catch (err) {
      setMsg({ type: 'error', text: extractApiError(err) })
    }
  }

  const handleToggleGps = async (order) => {
    const currentlyEnabled = order.delivery_tracking?.is_location_sharing_enabled
    const nextState = !currentlyEnabled
    try {
      await procurementApi.updateOrderLocation(order.id, {
        is_location_sharing_enabled: nextState,
        current_latitude: nextState ? gpsCoords.lat : null,
        current_longitude: nextState ? gpsCoords.lng : null,
      })
      setMsg({
        type: 'success',
        text: nextState ? 'Live delivery GPS sharing enabled.' : 'Live delivery GPS sharing disabled.',
      })
      await loadData()
    } catch (err) {
      setMsg({ type: 'error', text: extractApiError(err) })
    }
  }

  const handleAddInventory = async (e) => {
    e.preventDefault()
    try {
      await procurementApi.createInventory(invForm)
      setMsg({ type: 'success', text: 'Inventory item saved.' })
      setInvForm({ ingredient_name: '', category: 'Grains', available_quantity: '100.00', unit: 'kg', unit_price: '100.00' })
      await loadData()
    } catch (err) {
      setMsg({ type: 'error', text: extractApiError(err) })
    }
  }

  const handleSaveProfile = async (e) => {
    e.preventDefault()
    try {
      await profileApi.updateSupplier(profile)
      setMsg({ type: 'success', text: 'Supplier profile updated.' })
      await loadData()
    } catch (err) {
      setMsg({ type: 'error', text: extractApiError(err) })
    }
  }

  return (
    <DashboardLayout
      title="Supplier Logistics Portal"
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

      {activeTab === 'orders' && (
        <div className="space-y-6">
          <div className="grid grid-cols-1 sm:grid-cols-3 gap-4">
            <StatCard
              title="Pending Supply Requests"
              value={assignments.filter((a) => a.status === 'PENDING_RESPONSE').length}
              icon={ClipboardList}
              accent="amber"
            />
            <StatCard title="Procurement Orders" value={orders.length} icon={Truck} accent="indigo" />
            <StatCard title="Catalog Items" value={inventory.length} icon={Boxes} accent="emerald" />
          </div>

          <div className="bg-white border border-slate-200 rounded-xl p-5 space-y-3">
            <h2 className="text-sm font-semibold text-slate-900">Supply Assignment Offers</h2>
            {assignments.length === 0 ? (
              <p className="text-xs text-slate-500">No supply offers yet.</p>
            ) : (
              assignments.map((a) => (
                <div key={a.id} className="p-3.5 rounded-lg border border-slate-200 flex flex-wrap items-center justify-between gap-3">
                  <div>
                    <p className="text-sm font-semibold text-slate-900">{a.function_name}</p>
                    <p className="text-xs text-slate-500">
                      {a.booking_reference} · Event Date: {a.event_date}
                    </p>
                  </div>
                  <div className="flex items-center gap-2">
                    <StatusBadge status={a.status} />
                    {a.status === 'PENDING_RESPONSE' && (
                      <>
                        <button
                          type="button"
                          onClick={() => handleAssignmentDecision(a.id, 'ACCEPT')}
                          className="px-3 py-1.5 rounded-lg bg-emerald-600 text-white text-xs font-semibold"
                        >
                          Accept
                        </button>
                        <button
                          type="button"
                          onClick={() => handleAssignmentDecision(a.id, 'REJECT')}
                          className="px-3 py-1.5 rounded-lg bg-rose-600 text-white text-xs font-semibold"
                        >
                          Reject
                        </button>
                      </>
                    )}
                  </div>
                </div>
              ))
            )}
          </div>

          <div className="bg-white border border-slate-200 rounded-xl p-5 space-y-3">
            <h2 className="text-sm font-semibold text-slate-900">Active Procurement Orders & Delivery Tracking</h2>
            {orders.length === 0 ? (
              <p className="text-xs text-slate-500">No procurement orders dispatched yet.</p>
            ) : (
              orders.map((o) => (
                <div key={o.id} className="p-4 rounded-lg border border-slate-200 space-y-3">
                  <div className="flex flex-wrap items-center justify-between gap-2">
                    <div>
                      <p className="text-sm font-semibold text-slate-900">
                        {o.order_number} · Booking {o.booking_reference}
                      </p>
                      <p className="text-xs text-slate-500">Total Amount: ₹{o.total_amount}</p>
                    </div>
                    <StatusBadge status={o.status} />
                  </div>

                  <div className="flex flex-wrap items-center justify-between gap-3 pt-2 border-t border-slate-100">
                    <div className="flex flex-wrap gap-2">
                      {o.status === 'PENDING' && (
                        <button
                          type="button"
                          onClick={() => handleOrderStatus(o.id, 'ACCEPTED')}
                          className="px-3 py-1.5 rounded-lg bg-emerald-600 text-white text-xs font-semibold"
                        >
                          Confirm Order
                        </button>
                      )}
                      {o.status === 'ACCEPTED' && (
                        <button
                          type="button"
                          onClick={() => handleOrderStatus(o.id, 'PREPARING')}
                          className="px-3 py-1.5 rounded-lg bg-sky-600 text-white text-xs font-semibold"
                        >
                          6. Start Preparing
                        </button>
                      )}
                      {o.status === 'PREPARING' && (
                        <button
                          type="button"
                          onClick={() => handleOrderStatus(o.id, 'DISPATCHED')}
                          className="px-3 py-1.5 rounded-lg bg-violet-600 text-white text-xs font-semibold"
                        >
                          7. Dispatch Delivery
                        </button>
                      )}
                      {o.status === 'DISPATCHED' && (
                        <button
                          type="button"
                          onClick={() => handleOrderStatus(o.id, 'DELIVERED')}
                          className="px-3 py-1.5 rounded-lg bg-emerald-600 text-white text-xs font-semibold"
                        >
                          Mark Delivered
                        </button>
                      )}
                    </div>

                    {o.status === 'DISPATCHED' && (
                      <div className="flex items-center gap-2">
                        <input
                          type="text"
                          value={gpsCoords.lat}
                          onChange={(e) => setGpsCoords({ ...gpsCoords, lat: e.target.value })}
                          className="w-24 px-2 py-1 rounded border border-slate-300 text-xs"
                        />
                        <input
                          type="text"
                          value={gpsCoords.lng}
                          onChange={(e) => setGpsCoords({ ...gpsCoords, lng: e.target.value })}
                          className="w-24 px-2 py-1 rounded border border-slate-300 text-xs"
                        />
                        <button
                          type="button"
                          onClick={() => handleToggleGps(o)}
                          className={`px-3 py-1.5 rounded-lg text-xs font-semibold border ${
                            o.delivery_tracking?.is_location_sharing_enabled
                              ? 'bg-emerald-50 border-emerald-300 text-emerald-700'
                              : 'bg-slate-50 border-slate-300 text-slate-700'
                          }`}
                        >
                          {o.delivery_tracking?.is_location_sharing_enabled
                            ? 'Live GPS On (Turn Off)'
                            : 'Share Delivery GPS'}
                        </button>
                      </div>
                    )}
                  </div>
                </div>
              ))
            )}
          </div>
        </div>
      )}

      {activeTab === 'inventory' && (
        <div className="grid grid-cols-1 lg:grid-cols-3 gap-6">
          <form onSubmit={handleAddInventory} className="bg-white border border-slate-200 rounded-xl p-5 space-y-3 h-fit">
            <h2 className="text-sm font-semibold text-slate-900">Add Ingredient Stock</h2>
            <input
              type="text"
              required
              placeholder="Ingredient Name"
              value={invForm.ingredient_name}
              onChange={(e) => setInvForm({ ...invForm, ingredient_name: e.target.value })}
              className="w-full px-3 py-2 rounded-lg border border-slate-300 text-sm"
            />
            <input
              type="text"
              placeholder="Category"
              value={invForm.category}
              onChange={(e) => setInvForm({ ...invForm, category: e.target.value })}
              className="w-full px-3 py-2 rounded-lg border border-slate-300 text-sm"
            />
            <div className="grid grid-cols-3 gap-2">
              <input
                type="text"
                required
                placeholder="Qty"
                value={invForm.available_quantity}
                onChange={(e) => setInvForm({ ...invForm, available_quantity: e.target.value })}
                className="w-full px-3 py-2 rounded-lg border border-slate-300 text-sm"
              />
              <input
                type="text"
                required
                placeholder="Unit"
                value={invForm.unit}
                onChange={(e) => setInvForm({ ...invForm, unit: e.target.value })}
                className="w-full px-3 py-2 rounded-lg border border-slate-300 text-sm"
              />
              <input
                type="text"
                required
                placeholder="Price"
                value={invForm.unit_price}
                onChange={(e) => setInvForm({ ...invForm, unit_price: e.target.value })}
                className="w-full px-3 py-2 rounded-lg border border-slate-300 text-sm"
              />
            </div>
            <button type="submit" className="w-full py-2 rounded-lg bg-indigo-600 text-white text-xs font-semibold">
              Add Stock Item
            </button>
          </form>

          <div className="lg:col-span-2 bg-white border border-slate-200 rounded-xl overflow-hidden">
            <table className="w-full text-left text-xs">
              <thead className="bg-slate-50 text-slate-600 uppercase">
                <tr>
                  <th className="px-4 py-3">Ingredient</th>
                  <th className="px-4 py-3">Available</th>
                  <th className="px-4 py-3">Unit Price</th>
                  <th className="px-4 py-3">In Stock</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-100">
                {inventory.map((item) => (
                  <tr key={item.id}>
                    <td className="px-4 py-3 font-medium text-slate-900">{item.ingredient_name}</td>
                    <td className="px-4 py-3 text-slate-600">
                      {item.available_quantity} {item.unit}
                    </td>
                    <td className="px-4 py-3 text-slate-600">₹{item.unit_price}</td>
                    <td className="px-4 py-3">
                      <StatusBadge status={item.is_in_stock ? 'APPROVED' : 'REJECTED'} />
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </div>
      )}

      {activeTab === 'profile' && profile && (
        <form onSubmit={handleSaveProfile} className="bg-white border border-slate-200 rounded-xl p-6 max-w-2xl space-y-4">
          <h2 className="text-base font-semibold text-slate-900">Supplier Capacity & Profile</h2>
          <div>
            <label className="block text-xs font-medium text-slate-700 mb-1">Business Name</label>
            <input
              type="text"
              required
              value={profile.business_name}
              onChange={(e) => setProfile({ ...profile, business_name: e.target.value })}
              className="w-full px-3 py-2 rounded-lg border border-slate-300 text-sm"
            />
          </div>
          <div className="grid grid-cols-2 gap-4">
            <div>
              <label className="block text-xs font-medium text-slate-700 mb-1">Daily Delivery Capacity</label>
              <input
                type="number"
                min={1}
                value={profile.daily_delivery_capacity}
                onChange={(e) => setProfile({ ...profile, daily_delivery_capacity: Number(e.target.value) })}
                className="w-full px-3 py-2 rounded-lg border border-slate-300 text-sm"
              />
            </div>
            <div>
              <label className="block text-xs font-medium text-slate-700 mb-1">Service Radius (km)</label>
              <input
                type="number"
                min={1}
                value={profile.service_radius_km}
                onChange={(e) => setProfile({ ...profile, service_radius_km: Number(e.target.value) })}
                className="w-full px-3 py-2 rounded-lg border border-slate-300 text-sm"
              />
            </div>
          </div>
          <label className="flex items-center gap-2 text-sm text-slate-700">
            <input
              type="checkbox"
              checked={profile.is_available}
              onChange={(e) => setProfile({ ...profile, is_available: e.target.checked })}
            />
            Accepting new supply assignments
          </label>
          <button
            type="submit"
            className="px-5 py-2 rounded-lg bg-indigo-600 hover:bg-indigo-700 text-white text-sm font-semibold"
          >
            Save Supplier Profile
          </button>
        </form>
      )}
    </DashboardLayout>
  )
}
