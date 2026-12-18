import { useEffect, useRef } from 'react'
import L from 'leaflet'
import 'leaflet/dist/leaflet.css'

function createPinIcon(label, bgHex) {
  return L.divIcon({
    className: 'sc-custom-pin',
    html: `<div style="background:${bgHex};color:#fff;padding:3px 8px;border-radius:999px;font-size:11px;font-weight:600;white-space:nowrap;border:2px solid #fff;box-shadow:0 2px 6px rgba(15,23,42,0.28);">${label}</div>`,
    iconSize: [0, 0],
    iconAnchor: [24, 14],
  })
}

export default function LiveEventMap({
  venue,
  deliveries = [],
  authorizedChefs = [],
  interactivePick = false,
  onPickLocation,
  heightClass = 'h-72',
}) {
  const containerRef = useRef(null)
  const mapRef = useRef(null)
  const layerGroupRef = useRef(null)
  const pickHandlerRef = useRef(onPickLocation)

  useEffect(() => {
    pickHandlerRef.current = onPickLocation
  }, [onPickLocation])

  useEffect(() => {
    if (!containerRef.current || mapRef.current) return undefined

    const initialLat = venue?.latitude ? Number(venue.latitude) : 12.9716
    const initialLng = venue?.longitude ? Number(venue.longitude) : 77.5946

    const map = L.map(containerRef.current, {
      center: [initialLat, initialLng],
      zoom: 13,
      scrollWheelZoom: false,
    })

    L.tileLayer('https://{s}.tile.openstreetmap.org/{z}/{x}/{y}.png', {
      attribution: '&copy; OpenStreetMap contributors',
      maxZoom: 19,
    }).addTo(map)

    const layerGroup = L.layerGroup().addTo(map)
    mapRef.current = map
    layerGroupRef.current = layerGroup

    if (interactivePick) {
      map.on('click', (e) => {
        pickHandlerRef.current?.({
          latitude: e.latlng.lat.toFixed(6),
          longitude: e.latlng.lng.toFixed(6),
        })
      })
    }

    return () => {
      map.remove()
      mapRef.current = null
      layerGroupRef.current = null
    }
  }, [interactivePick])

  useEffect(() => {
    const map = mapRef.current
    const group = layerGroupRef.current
    if (!map || !group) return

    group.clearLayers()
    const bounds = []

    if (venue?.latitude && venue?.longitude) {
      const lat = Number(venue.latitude)
      const lng = Number(venue.longitude)
      L.marker([lat, lng], { icon: createPinIcon('Venue', '#4f46e5') })
        .bindPopup(`<strong>${venue.venue_name || 'Event Venue'}</strong><br/>${venue.address_line || ''}`)
        .addTo(group)
      bounds.push([lat, lng])
    }

    deliveries.forEach((d) => {
      if (d.is_location_sharing_enabled && d.current_latitude && d.current_longitude) {
        const lat = Number(d.current_latitude)
        const lng = Number(d.current_longitude)
        const eta = d.estimated_eta_minutes ? ` (~${d.estimated_eta_minutes} min ETA)` : ''
        L.marker([lat, lng], { icon: createPinIcon(`Delivery${eta}`, '#059669') })
          .bindPopup(`<strong>${d.supplier_name}</strong><br/>Order ${d.order_number}${eta}`)
          .addTo(group)
        bounds.push([lat, lng])
      }
    })

    authorizedChefs.forEach((c) => {
      if (c.current_latitude && c.current_longitude) {
        const lat = Number(c.current_latitude)
        const lng = Number(c.current_longitude)
        L.marker([lat, lng], { icon: createPinIcon(`Chef ${c.chef_name}`, '#d97706') })
          .bindPopup(`<strong>Head Chef: ${c.chef_name}</strong>`)
          .addTo(group)
        bounds.push([lat, lng])
      }
    })

    if (bounds.length === 1) {
      map.setView(bounds[0], 14)
    } else if (bounds.length > 1) {
      map.fitBounds(bounds, { padding: [40, 40], maxZoom: 15 })
    }
  }, [venue, deliveries, authorizedChefs])

  return (
    <div className="space-y-2">
      <div ref={containerRef} className={`${heightClass} w-full rounded-xl border border-slate-200 z-0`} />
      {interactivePick && (
        <p className="text-[11px] text-slate-500">
          Tip: Click anywhere on the map to automatically fill the venue GPS coordinates.
        </p>
      )}
    </div>
  )
}
