import { useCallback, useEffect, useState } from 'react'
import { ChefHat, ClipboardCheck, MapPin, UserCog } from 'lucide-react'
import { extractApiError } from '../../api/client'
import { profileApi, trackingApi, workforceApi } from '../../api/services'
import StatCard from '../../components/common/StatCard'
import StatusBadge from '../../components/common/StatusBadge'
import DashboardLayout from '../../components/layout/DashboardLayout'

const NAV_ITEMS = [
  { id: 'assignments', label: 'Duty Assignments & Prep', icon: ClipboardCheck },
  { id: 'profile', label: 'Chef Profile & Availability', icon: UserCog },
]

export default function ChefDashboard() {
  const [activeTab, setActiveTab] = useState('assignments')
  const [assignments, setAssignments] = useState([])
  const [profile, setProfile] = useState(null)
  const [skillsInput, setSkillsInput] = useState('')
  const [coords, setCoords] = useState({ lat: '12.971600', lng: '77.594600' })
  const [msg, setMsg] = useState({ type: '', text: '' })

  const loadData = useCallback(async () => {
    try {
      const [aRes, pRes] = await Promise.all([
        workforceApi.listChefAssignments(),
        profileApi.getChef(),
      ])
      setAssignments(aRes.data.results || aRes.data || [])
      setProfile(pRes.data)
      setSkillsInput((pRes.data.skills || []).join(', '))
    } catch {
      // Handled gracefully
    }
  }, [])

  useEffect(() => {
    loadData()
  }, [loadData])

  const handleRespond = async (id, decision) => {
    try {
      await workforceApi.respondChef(id, { decision, note: decision === 'REJECT' ? 'Unavailable' : 'Confirmed' })
      setMsg({ type: 'success', text: `Assignment ${decision.toLowerCase()}ed.` })
      await loadData()
    } catch (err) {
      setMsg({ type: 'error', text: extractApiError(err) })
    }
  }

  const handleStageUpdate = async (bookingId, stageNumber) => {
    try {
      await trackingApi.advanceStage(bookingId, { stage_number: stageNumber })
      setMsg({ type: 'success', text: `Updated event to Stage ${stageNumber}.` })
      await loadData()
    } catch (err) {
      setMsg({ type: 'error', text: extractApiError(err) })
    }
  }

  const handleToggleGps = async (assignment) => {
    const nextState = !assignment.is_location_sharing_enabled
    try {
      await workforceApi.updateChefLocation(assignment.id, {
        is_location_sharing_enabled: nextState,
        current_latitude: nextState ? coords.lat : null,
        current_longitude: nextState ? coords.lng : null,
      })
      setMsg({ type: 'success', text: nextState ? 'Chef GPS sharing enabled.' : 'Chef GPS sharing paused.' })
      await loadData()
    } catch (err) {
      setMsg({ type: 'error', text: extractApiError(err) })
    }
  }

  const handleSaveProfile = async (e) => {
    e.preventDefault()
    if (!profile) return
    try {
      const skills = skillsInput
        .split(',')
        .map((s) => s.trim())
        .filter(Boolean)
      await profileApi.updateChef({
        ...profile,
        skills,
      })
      setMsg({ type: 'success', text: 'Chef profile & availability saved.' })
      await loadData()
    } catch (err) {
      setMsg({ type: 'error', text: extractApiError(err) })
    }
  }

  return (
    <DashboardLayout
      title="Head Chef Workspace"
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

      {activeTab === 'assignments' && (
        <div className="space-y-6">
          <div className="grid grid-cols-1 sm:grid-cols-3 gap-4">
            <StatCard
              title="Pending Offers"
              value={assignments.filter((a) => a.status === 'PENDING_RESPONSE').length}
              icon={ClipboardCheck}
              accent="amber"
            />
            <StatCard
              title="Active Duties"
              value={assignments.filter((a) => a.status === 'ACCEPTED').length}
              icon={ChefHat}
              accent="emerald"
            />
            <StatCard
              title="Rating"
              value={profile ? `★ ${profile.average_rating}` : '—'}
              icon={MapPin}
              accent="indigo"
            />
          </div>

          <div className="space-y-4">
            {assignments.length === 0 ? (
              <div className="bg-white border border-slate-200 rounded-xl p-8 text-center text-sm text-slate-500">
                No duty assignments yet. Ensure your profile availability is enabled.
              </div>
            ) : (
              assignments.map((a) => (
                <div key={a.id} className="bg-white border border-slate-200 rounded-xl p-5 space-y-4">
                  <div className="flex flex-wrap items-center justify-between gap-2">
                    <div>
                      <h3 className="text-base font-semibold text-slate-900">{a.function_name}</h3>
                      <p className="text-xs text-slate-500">
                        {a.booking_reference} · Date: {a.event_date} · Match Score: {a.recommendation_score}
                      </p>
                    </div>
                    <StatusBadge status={a.status} />
                  </div>

                  {a.status === 'PENDING_RESPONSE' && (
                    <div className="flex gap-2">
                      <button
                        type="button"
                        onClick={() => handleRespond(a.id, 'ACCEPT')}
                        className="px-4 py-2 rounded-lg bg-emerald-600 hover:bg-emerald-700 text-white text-xs font-semibold"
                      >
                        Accept Duty
                      </button>
                      <button
                        type="button"
                        onClick={() => handleRespond(a.id, 'REJECT')}
                        className="px-4 py-2 rounded-lg bg-rose-600 hover:bg-rose-700 text-white text-xs font-semibold"
                      >
                        Reject Duty
                      </button>
                    </div>
                  )}

                  {a.status === 'ACCEPTED' && (
                    <div className="flex flex-wrap items-center justify-between gap-3 pt-3 border-t border-slate-100">
                      <div className="flex flex-wrap gap-2">
                        <button
                          type="button"
                          onClick={() => handleStageUpdate(a.booking, 8)}
                          className="px-3 py-1.5 rounded-lg bg-indigo-600 hover:bg-indigo-700 text-white text-xs font-semibold"
                        >
                          8. Start Kitchen Prep
                        </button>
                        <button
                          type="button"
                          onClick={() => handleStageUpdate(a.booking, 9)}
                          className="px-3 py-1.5 rounded-lg bg-indigo-600 hover:bg-indigo-700 text-white text-xs font-semibold"
                        >
                          9. Food Prep Completed
                        </button>
                        <button
                          type="button"
                          onClick={() => handleStageUpdate(a.booking, 10)}
                          className="px-3 py-1.5 rounded-lg bg-emerald-600 hover:bg-emerald-700 text-white text-xs font-semibold"
                        >
                          10. Start Event Service
                        </button>
                      </div>

                      <div className="flex items-center gap-2">
                        <input
                          type="text"
                          value={coords.lat}
                          onChange={(e) => setCoords({ ...coords, lat: e.target.value })}
                          className="w-24 px-2 py-1 rounded border border-slate-300 text-xs"
                          placeholder="Lat"
                        />
                        <input
                          type="text"
                          value={coords.lng}
                          onChange={(e) => setCoords({ ...coords, lng: e.target.value })}
                          className="w-24 px-2 py-1 rounded border border-slate-300 text-xs"
                          placeholder="Lng"
                        />
                        <button
                          type="button"
                          onClick={() => handleToggleGps(a)}
                          className={`px-3 py-1.5 rounded-lg text-xs font-semibold border ${
                            a.is_location_sharing_enabled
                              ? 'bg-emerald-50 border-emerald-300 text-emerald-700'
                              : 'bg-slate-50 border-slate-300 text-slate-700'
                          }`}
                        >
                          {a.is_location_sharing_enabled ? 'GPS Active (Pause)' : 'Share GPS'}
                        </button>
                      </div>
                    </div>
                  )}
                </div>
              ))
            )}
          </div>
        </div>
      )}

      {activeTab === 'profile' && profile && (
        <form onSubmit={handleSaveProfile} className="bg-white border border-slate-200 rounded-xl p-6 max-w-2xl space-y-4">
          <h2 className="text-base font-semibold text-slate-900">Professional Chef Profile</h2>
          <div>
            <label className="block text-xs font-medium text-slate-700 mb-1">Skills (comma separated)</label>
            <input
              type="text"
              value={skillsInput}
              onChange={(e) => setSkillsInput(e.target.value)}
              placeholder="North Indian, Banquet, Continental"
              className="w-full px-3 py-2 rounded-lg border border-slate-300 text-sm"
            />
          </div>
          <div>
            <label className="block text-xs font-medium text-slate-700 mb-1">Specialties</label>
            <input
              type="text"
              value={profile.specialties || ''}
              onChange={(e) => setProfile({ ...profile, specialties: e.target.value })}
              className="w-full px-3 py-2 rounded-lg border border-slate-300 text-sm"
            />
          </div>
          <div className="grid grid-cols-2 gap-4">
            <div>
              <label className="block text-xs font-medium text-slate-700 mb-1">Experience (Years)</label>
              <input
                type="number"
                min={0}
                value={profile.experience_years}
                onChange={(e) => setProfile({ ...profile, experience_years: Number(e.target.value) })}
                className="w-full px-3 py-2 rounded-lg border border-slate-300 text-sm"
              />
            </div>
            <div>
              <label className="block text-xs font-medium text-slate-700 mb-1">Max Guest Capacity</label>
              <input
                type="number"
                min={10}
                value={profile.max_guest_capacity}
                onChange={(e) => setProfile({ ...profile, max_guest_capacity: Number(e.target.value) })}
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
            Available for new catering assignments
          </label>
          <button
            type="submit"
            className="px-5 py-2 rounded-lg bg-indigo-600 hover:bg-indigo-700 text-white text-sm font-semibold"
          >
            Save Profile
          </button>
        </form>
      )}
    </DashboardLayout>
  )
}
