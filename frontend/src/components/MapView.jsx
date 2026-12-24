import { useEffect, useMemo } from 'react'
import L from 'leaflet'
import { GeoJSON, ImageOverlay, MapContainer, ScaleControl, TileLayer, useMap } from 'react-leaflet'

const SOURCE_STYLES = {
  revenue_parcels: { color: '#2563eb', weight: 1.2, fillOpacity: 0.05, dashArray: '5 4' },
  municipal_utility_parcels: { color: '#7c3aed', weight: 1.3, fillOpacity: 0.04, dashArray: '2 5' },
  drone_footprints: { color: '#0f766e', weight: 1.4, fillOpacity: 0.28 },
  building_extraction: { color: '#f97316', weight: 1.1, fillOpacity: 0.18 },
  ground_truth_points: { color: '#b45309' },
  gnss_control_points: { color: '#be123c' },
}

const EVIDENCE_STYLES = {
  revenue_parcels: { color: '#1d4ed8', weight: 3.2, fillOpacity: 0.16, dashArray: '7 5' },
  municipal_utility_parcels: { color: '#7c3aed', weight: 3.2, fillOpacity: 0.16, dashArray: '2 4' },
  building_extraction: { color: '#f97316', weight: 2.4, fillOpacity: 0.3 },
}

export function confidenceColor(confidence) {
  if (confidence >= 0.8) return '#15803d'
  if (confidence >= 0.6) return '#c2410c'
  return '#b91c1c'
}

function boundsOf(geojson) {
  const bounds = { minX: Infinity, minY: Infinity, maxX: -Infinity, maxY: -Infinity }
  const walk = (coords) => {
    if (typeof coords[0] === 'number') {
      const [x, y] = coords
      bounds.minX = Math.min(bounds.minX, x)
      bounds.minY = Math.min(bounds.minY, y)
      bounds.maxX = Math.max(bounds.maxX, x)
      bounds.maxY = Math.max(bounds.maxY, y)
      return
    }
    for (const c of coords) walk(c)
  }
  for (const f of geojson?.features || []) {
    if (f.geometry?.coordinates) walk(f.geometry.coordinates)
  }
  if (!Number.isFinite(bounds.minX)) return null
  return [
    [bounds.minY, bounds.minX],
    [bounds.maxY, bounds.maxX],
  ]
}

function Focus({ bounds }) {
  const map = useMap()
  useEffect(() => {
    if (!bounds) return undefined
    const fit = () => map.fitBounds(bounds, { padding: [30, 30], maxZoom: 18 })
    fit()
    // Keep the demo site framed when the browser window changes size.
    const observer = new ResizeObserver(() => {
      map.invalidateSize()
      fit()
    })
    observer.observe(map.getContainer())
    return () => observer.disconnect()
  }, [bounds, map])
  return null
}

function pointLayer(color) {
  return (feature, latlng) => {
    const isGnss = feature.properties?._layer === 'gnss_control_points'
    return L.circleMarker(latlng, {
      radius: isGnss ? 6 : 5,
      color: '#ffffff',
      weight: 1.5,
      fillColor: color,
      fillOpacity: 0.95,
    })
  }
}

export default function MapView({ layers, visible, raster, harmonized, selectedConflict }) {
  const focusBounds = useMemo(() => {
    if (selectedConflict) {
      const geo = { type: 'FeatureCollection', features: selectedConflict.evidence.map((e) => ({ geometry: e.geometry })) }
      return boundsOf(geo) || boundsOf(harmonized)
    }
    return null
  }, [selectedConflict, harmonized])

  const evidenceBySource = useMemo(() => {
    const out = {}
    for (const item of selectedConflict?.evidence || []) {
      if (!item.geometry) continue
      out[item.source] = out[item.source] || { type: 'FeatureCollection', features: [] }
      out[item.source].features.push({
        type: 'Feature',
        geometry: item.geometry,
        properties: { id: item.id, label: item.label },
      })
    }
    return out
  }, [selectedConflict])

  const orthoBounds = raster?.bounds_wgs84
  const siteBounds = useMemo(() => {
    if (!orthoBounds || orthoBounds.length !== 4) return null
    return [
      [orthoBounds[1], orthoBounds[0]],
      [orthoBounds[3], orthoBounds[2]],
    ]
  }, [orthoBounds])

  return (
    <MapContainer
      center={[18.5204, 73.8567]}
      zoom={16}
      minZoom={14}
      maxZoom={21}
      zoomSnap={0.25}
      zoomDelta={0.5}
      preferCanvas
      style={{ height: '100%', width: '100%' }}
    >
      <TileLayer
        url="https://{s}.tile.openstreetmap.org/{z}/{x}/{y}.png"
        attribution='&copy; <a href="https://www.openstreetmap.org/copyright">OpenStreetMap</a> contributors'
        maxNativeZoom={19}
      />
      <ScaleControl position="bottomleft" imperial={false} />

      {visible.ortho && orthoBounds && raster?.url && (
        <ImageOverlay url={raster.url} bounds={[[orthoBounds[1], orthoBounds[0]], [orthoBounds[3], orthoBounds[2]]]} opacity={0.92} />
      )}

      {Object.entries(SOURCE_STYLES).map(([key, style]) => {
        if (!visible[key] || !layers[key]) return null
        const isPoint = key.endsWith('_points')
        return (
          <GeoJSON
            key={`${key}-${layers[key].features.length}`}
            data={layers[key]}
            style={() => style}
            pointToLayer={isPoint ? pointLayer(style.color) : undefined}
            onEachFeature={(feature, layer) => {
              if (!isPoint) {
                const p = feature.properties || {}
                layer.bindTooltip(
                  `<b>${p.survey_no || p.parcel_id || p.footprint_id || p.municipal_uid || p.id || key}</b><br/>${key.replaceAll('_', ' ')}`,
                  { sticky: true },
                )
              }
            }}
          />
        )
      })}

      {visible.harmonized_cadastral && harmonized && (
        <GeoJSON
          key={`harmonized-${harmonized.features.length}-${harmonized.features.map((f) => f.properties.status).join('').length}`}
          data={harmonized}
          style={(feature) => {
            const confidence = feature.properties.confidence
            const color = confidenceColor(confidence)
            const rejected = feature.properties.status === 'rejected'
            return {
              color: rejected ? '#64748b' : color,
              weight: 1.6,
              fillColor: color,
              fillOpacity: rejected ? 0.12 : 0.36,
            }
          }}
          onEachFeature={(feature, layer) => {
            const p = feature.properties
            layer.bindTooltip(
              `<b>${p.survey_no || p.parcel_id}</b><br/>${p.owner_name || 'Owner not recorded'}<br/>` +
                `confidence ${Number(p.confidence).toFixed(2)} · ${p.status.replaceAll('_', ' ')}<br/>` +
                `${p.building_count} building(s) · ${p.sources.length} source(s)`,
              { sticky: true },
            )
          }}
        />
      )}

      {Object.entries(evidenceBySource).map(([source, data]) => (
        <GeoJSON
          key={`evidence-${source}-${selectedConflict?.id}`}
          data={data}
          style={() => EVIDENCE_STYLES[source] || { color: '#111827', weight: 3, fillOpacity: 0.2 }}
          pointToLayer={(feature, latlng) => L.circleMarker(latlng, { radius: 7, color: '#111827', weight: 2, fillColor: '#f59e0b', fillOpacity: 1 })}
        />
      ))}

      <Focus bounds={focusBounds || siteBounds} />
    </MapContainer>
  )
}
