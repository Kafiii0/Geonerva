import { useEffect, useRef, useState } from "react";
import maplibregl from "maplibre-gl";
import "maplibre-gl/dist/maplibre-gl.css";
import { registerMapIcons } from "./mapIcons";
import type {
  BmkgEarthquakeResponse,
  MerapiWeatherResponse,
  NasaFirmsResponse,
  RecommendedShelterSite,
  StudyAreaSummary,
  VolcanoDirectoryItem
} from "../types";

interface MerapiMapProps {
  volcanoes: VolcanoDirectoryItem[];
  selectedVolcanoCode: string;
  selectedCenter: [number, number] | null;
  onSelectVolcano: (code: string) => void;
  pickOriginMode: boolean;
  pickedOrigin: [number, number] | null;
  onPickOrigin: (coords: [number, number]) => void;
  liveRouteGeoJson: GeoJSON.FeatureCollection | null;
  blockedRouteGeoJson?: GeoJSON.FeatureCollection | null;
  liveDestCoords: [number, number] | null;
  recommendedSites: RecommendedShelterSite[];
  studyArea: StudyAreaSummary | null;
  activeRouteEdgeIds: string[];
  blockedEdgeIds: string[];
  hazardRadiusKm: number | null;
  showImpactSim?: boolean;
  bmkg: BmkgEarthquakeResponse | null;
  weather: MerapiWeatherResponse | null;
  firms: NasaFirmsResponse | null;
  flyTrigger: number;
}

function buildCirclePolygon(
  center: [number, number],
  radiusKm: number,
  steps = 64
): GeoJSON.Feature<GeoJSON.Polygon> {
  const [lon, lat] = center;
  const coords: [number, number][] = [];
  const latRad = (lat * Math.PI) / 180;
  const degLat = radiusKm / 111.32;
  const degLon = radiusKm / (111.32 * Math.cos(latRad));

  for (let i = 0; i <= steps; i += 1) {
    const angle = (i / steps) * 2 * Math.PI;
    coords.push([lon + degLon * Math.cos(angle), lat + degLat * Math.sin(angle)]);
  }

  return {
    type: "Feature",
    properties: { radius_km: radiusKm },
    geometry: {
      type: "Polygon",
      coordinates: [coords]
    }
  };
}

function buildWindWedgePolygon(
  center: [number, number],
  windFromDeg: number,
  radiusKm: number
): GeoJSON.Feature<GeoJSON.Polygon> {
  const [lon, lat] = center;
  const downwindDeg = (windFromDeg + 180) % 360;
  const startDeg = downwindDeg - 25;
  const endDeg = downwindDeg + 25;
  const latRad = (lat * Math.PI) / 180;
  const coords: [number, number][] = [[lon, lat]];

  for (let i = 0; i <= 20; i += 1) {
    const bearing = startDeg + ((endDeg - startDeg) * i) / 20;
    const rad = (bearing * Math.PI) / 180;
    const dLat = (radiusKm * Math.cos(rad)) / 111.32;
    const dLon = (radiusKm * Math.sin(rad)) / (111.32 * Math.cos(latRad));
    coords.push([lon + dLon, lat + dLat]);
  }
  coords.push([lon, lat]);

  return {
    type: "Feature",
    properties: { downwind_deg: downwindDeg },
    geometry: {
      type: "Polygon",
      coordinates: [coords]
    }
  };
}

export function MerapiMap({
  volcanoes,
  selectedVolcanoCode,
  selectedCenter,
  onSelectVolcano,
  pickOriginMode,
  pickedOrigin,
  onPickOrigin,
  liveRouteGeoJson,
  blockedRouteGeoJson = null,
  liveDestCoords,
  recommendedSites,
  studyArea,
  activeRouteEdgeIds,
  blockedEdgeIds,
  hazardRadiusKm,
  showImpactSim = false,
  bmkg,
  weather,
  firms,
  flyTrigger
}: MerapiMapProps) {
  const containerRef = useRef<HTMLDivElement | null>(null);
  const windCanvasRef = useRef<HTMLCanvasElement | null>(null);
  const mapRef = useRef<maplibregl.Map | null>(null);
  const mapLoadedRef = useRef<boolean>(false);
  const [basemapMode, setBasemapMode] = useState<"satellite" | "street">("satellite");
  const [wmsLayer, setWmsLayer] = useState<string>("off");
  const onSelectRef = useRef(onSelectVolcano);
  onSelectRef.current = onSelectVolcano;
  const pickModeRef = useRef(pickOriginMode);
  pickModeRef.current = pickOriginMode;
  const onPickOriginRef = useRef(onPickOrigin);
  onPickOriginRef.current = onPickOrigin;

  useEffect(() => {
    if (!containerRef.current || mapRef.current) return;

    const map = new maplibregl.Map({
      container: containerRef.current,
      style: {
        version: 8,
        sources: {
          satellite: {
            type: "raster",
            tiles: [
              "https://server.arcgisonline.com/ArcGIS/rest/services/World_Imagery/MapServer/tile/{z}/{y}/{x}"
            ],
            tileSize: 256,
            attribution: "Esri, Maxar, Earthstar Geographics"
          },
          "satellite-labels": {
            type: "raster",
            tiles: [
              "https://server.arcgisonline.com/ArcGIS/rest/services/Reference/World_Boundaries_and_Places/MapServer/tile/{z}/{y}/{x}"
            ],
            tileSize: 256
          },
          osm: {
            type: "raster",
            tiles: ["https://tile.openstreetmap.org/{z}/{x}/{y}.png"],
            tileSize: 256,
            attribution: "OpenStreetMap"
          }
        },
        layers: [
          {
            id: "satellite-basemap",
            type: "raster",
            source: "satellite",
            layout: { visibility: "visible" }
          },
          {
            id: "satellite-labels-layer",
            type: "raster",
            source: "satellite-labels",
            layout: { visibility: "visible" }
          },
          {
            id: "osm-basemap",
            type: "raster",
            source: "osm",
            layout: { visibility: "none" },
            paint: {
              "raster-opacity": 0.92,
              "raster-saturation": -0.15
            }
          }
        ]
      },
      center: [117.5, -2.4],
      zoom: 4.3
    });

    map.addControl(new maplibregl.NavigationControl(), "bottom-right");
    map.on("load", () => {
      mapLoadedRef.current = true;
    });
    map.on("click", (event) => {
      if (!pickModeRef.current) return;
      onPickOriginRef.current([event.lngLat.lng, event.lngLat.lat]);
    });
    mapRef.current = map;

    return () => {
      mapLoadedRef.current = false;
      map.remove();
      mapRef.current = null;
    };
  }, []);

  useEffect(() => {
    const map = mapRef.current;
    if (!map || !selectedCenter || flyTrigger === 0) return;
    map.flyTo({
      center: selectedCenter,
      zoom: 11.2,
      duration: 900
    });
  }, [selectedCenter, flyTrigger]);

  useEffect(() => {
    const map = mapRef.current;
    if (!map) return;

    const volcanoFeatures: GeoJSON.Feature[] = volcanoes
      .filter((v) => v.latitude !== null && v.longitude !== null)
      .map((v) => ({
        type: "Feature",
        properties: {
          volcano_code: v.volcano_code,
          volcano_name: v.volcano_name,
          province: v.province,
          alert_level: v.alert_level,
          alert_rank: v.alert_rank,
          is_selected: v.volcano_code === selectedVolcanoCode
        },
        geometry: {
          type: "Point",
          coordinates: [v.longitude as number, v.latitude as number]
        }
      }));

    const volcanoesGeoJson: GeoJSON.FeatureCollection = {
      type: "FeatureCollection",
      features: volcanoFeatures
    };

    const quakeFeatures: GeoJSON.Feature[] = [];
    const allQuakes = [
      ...(bmkg?.latest_quake ? [bmkg.latest_quake] : []),
      ...(bmkg?.felt_quakes ?? [])
    ];
    const seenQuake = new Set<string>();
    for (const q of allQuakes) {
      if (!q.coordinates) continue;
      const key = `${q.occurred_at}-${q.magnitude}`;
      if (seenQuake.has(key)) continue;
      seenQuake.add(key);
      quakeFeatures.push({
        type: "Feature",
        properties: {
          magnitude: q.magnitude,
          region: q.region,
          occurred_at: q.occurred_at,
          depth_km: q.depth_km
        },
        geometry: {
          type: "Point",
          coordinates: [q.coordinates[1], q.coordinates[0]]
        }
      });
    }

    const quakesGeoJson: GeoJSON.FeatureCollection = {
      type: "FeatureCollection",
      features: quakeFeatures
    };

    const firmsGeoJson: GeoJSON.FeatureCollection = {
      type: "FeatureCollection",
      features: (firms?.hotspots ?? []).map((h) => ({
        type: "Feature",
        properties: {
          bright_ti4_k: h.bright_ti4_k,
          frp_mw: h.frp_mw,
          acq_date: h.acq_date,
          acq_time: h.acq_time
        },
        geometry: {
          type: "Point",
          coordinates: [h.longitude, h.latitude]
        }
      }))
    };

    const recSheltersGeoJson: GeoJSON.FeatureCollection = {
      type: "FeatureCollection",
      features: recommendedSites.map((s) => ({
        type: "Feature",
        properties: {
          place_name: s.place_name,
          road_name: s.road_name,
          distance_from_summit_km: s.distance_from_summit_km,
          suggested_capacity: s.suggested_capacity,
          wind_safe: s.wind_safe
        },
        geometry: {
          type: "Point",
          coordinates: [s.longitude, s.latitude]
        }
      }))
    };

    const blockedSet = new Set(blockedEdgeIds);
    const routeSet = new Set(activeRouteEdgeIds);
    const enrichedRoads: GeoJSON.FeatureCollection | null = studyArea
      ? {
          ...studyArea.graph_geojson,
          features: studyArea.graph_geojson.features.map((feature) => {
            const edgeId = String(feature.properties?.edge_id ?? "");
            return {
              ...feature,
              properties: {
                ...feature.properties,
                is_blocked: blockedSet.has(edgeId),
                is_active_route: routeSet.has(edgeId)
              }
            };
          })
        }
      : null;

    const ringCenter = selectedCenter;
    const hideSyntheticRings = wmsLayer !== "off";
    const radiusGeoJson: GeoJSON.FeatureCollection = {
      type: "FeatureCollection",
      features:
        ringCenter && hazardRadiusKm && !hideSyntheticRings && !showImpactSim
          ? [buildCirclePolygon(ringCenter, hazardRadiusKm)]
          : []
    };

    const baseR = Math.max(1, hazardRadiusKm ?? 2);
    const impactSimGeoJson: GeoJSON.FeatureCollection = {
      type: "FeatureCollection",
      features:
        ringCenter && showImpactSim && !hideSyntheticRings
          ? [
              {
                ...buildCirclePolygon(ringCenter, Number((baseR * 4.5).toFixed(1))),
                properties: { tier: "low", color: "#D97706", opacity: 0.08 }
              },
              {
                ...buildCirclePolygon(ringCenter, Number((baseR * 2.2).toFixed(1))),
                properties: { tier: "medium", color: "#EA580C", opacity: 0.13 }
              },
              {
                ...buildCirclePolygon(ringCenter, Number(baseR.toFixed(1))),
                properties: { tier: "high", color: "#DC2626", opacity: 0.22 }
              }
            ]
          : []
    };

    const windRadiusKm = Math.max((hazardRadiusKm ?? 4) * 2.2, 8);
    const windGeoJson: GeoJSON.FeatureCollection = {
      type: "FeatureCollection",
      features:
        ringCenter && weather && !weather.is_fallback && weather.wind_direction_deg != null
          ? [buildWindWedgePolygon(ringCenter, weather.wind_direction_deg, windRadiusKm)]
          : []
    };

    const originGeoJson: GeoJSON.FeatureCollection = {
      type: "FeatureCollection",
      features: pickedOrigin
        ? [
            {
              type: "Feature",
              properties: { label: "Titik Awal" },
              geometry: { type: "Point", coordinates: pickedOrigin }
            }
          ]
        : []
    };

    const destGeoJson: GeoJSON.FeatureCollection = {
      type: "FeatureCollection",
      features: liveDestCoords
        ? [
            {
              type: "Feature",
              properties: { label: "Titik Aman" },
              geometry: { type: "Point", coordinates: liveDestCoords }
            }
          ]
        : []
    };

    const emptyCollection: GeoJSON.FeatureCollection = {
      type: "FeatureCollection",
      features: []
    };

    const syncLayers = () => {
      registerMapIcons(map);
      if (map.getSource("blocked-evac-route")) {
        (map.getSource("blocked-evac-route") as maplibregl.GeoJSONSource).setData(
          blockedRouteGeoJson ?? emptyCollection
        );
      } else {
        map.addSource("blocked-evac-route", {
          type: "geojson",
          data: blockedRouteGeoJson ?? emptyCollection
        });
        map.addLayer({
          id: "blocked-evac-route-line",
          type: "line",
          source: "blocked-evac-route",
          paint: {
            "line-color": "#DC2626",
            "line-width": 4,
            "line-dasharray": [2, 2],
            "line-opacity": 0.9
          }
        });
      }

      if (map.getSource("live-evac-route")) {
        (map.getSource("live-evac-route") as maplibregl.GeoJSONSource).setData(
          liveRouteGeoJson ?? emptyCollection
        );
      } else {
        map.addSource("live-evac-route", {
          type: "geojson",
          data: liveRouteGeoJson ?? emptyCollection
        });
        map.addLayer({
          id: "live-evac-route-casing",
          type: "line",
          source: "live-evac-route",
          paint: { "line-color": "#0F172A", "line-width": 8 }
        });
        map.addLayer({
          id: "live-evac-route-line",
          type: "line",
          source: "live-evac-route",
          paint: { "line-color": "#14B8A6", "line-width": 4.5 }
        });
      }

      const wmsSourceId = "magma-wms-zonasi";
      const wmsLayerId = "magma-wms-zonasi-layer";
      if (map.getLayer(wmsLayerId)) {
        map.removeLayer(wmsLayerId);
      }
      if (map.getSource(wmsSourceId)) {
        map.removeSource(wmsSourceId);
      }
      if (wmsLayer !== "off") {
        const apiBase = ((import.meta.env.VITE_API_BASE_URL as string | undefined) ?? "").replace(/\/$/, "");
        map.addSource(wmsSourceId, {
          type: "raster",
          tiles: [`${apiBase}/api/magma/wms?bbox={bbox-epsg-3857}&layers=${encodeURIComponent(wmsLayer)}`],
          tileSize: 256,
          attribution: "MAGMA Indonesia, PVMBG"
        });
        map.addLayer(
          {
            id: wmsLayerId,
            type: "raster",
            source: wmsSourceId,
            paint: { "raster-opacity": 0.65 }
          },
          "live-evac-route-casing"
        );
      }

      if (map.getSource("picked-origin-pin")) {
        (map.getSource("picked-origin-pin") as maplibregl.GeoJSONSource).setData(originGeoJson);
      } else {
        map.addSource("picked-origin-pin", { type: "geojson", data: originGeoJson });
        map.addLayer({
          id: "picked-origin-point",
          type: "circle",
          source: "picked-origin-pin",
          paint: {
            "circle-radius": 8,
            "circle-color": "#0F172A",
            "circle-stroke-color": "#FFFFFF",
            "circle-stroke-width": 2.5
          }
        });
      }

      if (map.getSource("live-dest-pin")) {
        (map.getSource("live-dest-pin") as maplibregl.GeoJSONSource).setData(destGeoJson);
      } else {
        map.addSource("live-dest-pin", { type: "geojson", data: destGeoJson });
        map.addLayer({
          id: "live-dest-point",
          type: "circle",
          source: "live-dest-pin",
          paint: {
            "circle-radius": 9,
            "circle-color": "#10B981",
            "circle-stroke-color": "#FFFFFF",
            "circle-stroke-width": 3
          }
        });
      }

      if (map.getSource("impact-sim-zones")) {
        (map.getSource("impact-sim-zones") as maplibregl.GeoJSONSource).setData(impactSimGeoJson);
      } else {
        map.addSource("impact-sim-zones", { type: "geojson", data: impactSimGeoJson });
        map.addLayer({
          id: "impact-sim-zones-fill",
          type: "fill",
          source: "impact-sim-zones",
          paint: {
            "fill-color": ["get", "color"],
            "fill-opacity": ["get", "opacity"]
          }
        });
        map.addLayer({
          id: "impact-sim-zones-outline",
          type: "line",
          source: "impact-sim-zones",
          paint: {
            "line-color": ["get", "color"],
            "line-width": 1.6,
            "line-dasharray": [3, 2]
          }
        });
      }

      if (map.getSource("wind-dispersion-sector")) {
        (map.getSource("wind-dispersion-sector") as maplibregl.GeoJSONSource).setData(windGeoJson);
      } else {
        map.addSource("wind-dispersion-sector", { type: "geojson", data: windGeoJson });
        map.addLayer({
          id: "wind-dispersion-fill",
          type: "fill",
          source: "wind-dispersion-sector",
          paint: { "fill-color": "#38BDF8", "fill-opacity": 0.06 }
        });
        map.addLayer({
          id: "wind-dispersion-outline",
          type: "line",
          source: "wind-dispersion-sector",
          paint: { "line-color": "#38BDF8", "line-width": 1.1, "line-opacity": 0.32, "line-dasharray": [2, 3] }
        });
      }

      if (map.getSource("merapi-hazard-ring")) {
        (map.getSource("merapi-hazard-ring") as maplibregl.GeoJSONSource).setData(radiusGeoJson);
      } else {
        map.addSource("merapi-hazard-ring", { type: "geojson", data: radiusGeoJson });
        map.addLayer({
          id: "merapi-hazard-fill",
          type: "fill",
          source: "merapi-hazard-ring",
          paint: { "fill-color": "#EA580C", "fill-opacity": 0.12 }
        });
        map.addLayer({
          id: "merapi-hazard-outline",
          type: "line",
          source: "merapi-hazard-ring",
          paint: { "line-color": "#EA580C", "line-width": 1.5, "line-dasharray": [3, 2] }
        });
      }

      if (enrichedRoads) {
        if (map.getSource("merapi-roads")) {
          (map.getSource("merapi-roads") as maplibregl.GeoJSONSource).setData(enrichedRoads);
        } else {
          map.addSource("merapi-roads", { type: "geojson", data: enrichedRoads });
          map.addLayer({
            id: "merapi-roads-normal",
            type: "line",
            source: "merapi-roads",
            filter: ["all", ["==", ["get", "in_hazard_zone"], false], ["==", ["get", "is_blocked"], false]],
            paint: { "line-color": "#0F766E", "line-width": 3, "line-opacity": 0.78 }
          });
          map.addLayer({
            id: "merapi-roads-hazard",
            type: "line",
            source: "merapi-roads",
            filter: ["all", ["==", ["get", "in_hazard_zone"], true], ["==", ["get", "is_blocked"], false]],
            paint: { "line-color": "#EA580C", "line-width": 3.5, "line-dasharray": [2, 1.5] }
          });
          map.addLayer({
            id: "merapi-roads-blocked",
            type: "line",
            source: "merapi-roads",
            filter: ["==", ["get", "is_blocked"], true],
            paint: { "line-color": "#DC2626", "line-width": 5, "line-dasharray": [1.2, 1.2] }
          });
          map.addLayer({
            id: "merapi-roads-route-casing",
            type: "line",
            source: "merapi-roads",
            filter: ["==", ["get", "is_active_route"], true],
            paint: { "line-color": "#0F172A", "line-width": 8 }
          });
          map.addLayer({
            id: "merapi-roads-route",
            type: "line",
            source: "merapi-roads",
            filter: ["==", ["get", "is_active_route"], true],
            paint: { "line-color": "#14B8A6", "line-width": 4.5 }
          });
        }
      }

      if (studyArea) {
        if (map.getSource("merapi-shelters")) {
          (map.getSource("merapi-shelters") as maplibregl.GeoJSONSource).setData(studyArea.shelters_geojson);
        } else {
          map.addSource("merapi-shelters", { type: "geojson", data: studyArea.shelters_geojson });
          map.addLayer({
            id: "merapi-shelters-circle",
            type: "symbol",
            source: "merapi-shelters",
            layout: {
              "icon-image": "shelter-marker",
              "icon-size": 0.9,
              "icon-allow-overlap": true
            }
          });
        }
      }

      if (map.getSource("bmkg-quakes")) {
        (map.getSource("bmkg-quakes") as maplibregl.GeoJSONSource).setData(quakesGeoJson);
      } else {
        map.addSource("bmkg-quakes", { type: "geojson", data: quakesGeoJson });
        map.addLayer({
          id: "bmkg-quakes-point",
          type: "symbol",
          source: "bmkg-quakes",
          layout: {
            "icon-image": "quake-marker",
            "icon-size": 0.9,
            "icon-allow-overlap": true
          }
        });
        map.on("click", "bmkg-quakes-point", (event) => {
          const f = event.features?.[0];
          if (!f || f.geometry.type !== "Point") return;
          const p = f.properties ?? {};
          new maplibregl.Popup({ offset: 10 })
            .setLngLat(f.geometry.coordinates as [number, number])
            .setHTML(
              `<div style="color:#0F172A;font-size:12px;">
                <strong>Gempa M ${String(p.magnitude)}</strong><br/>
                ${String(p.region)}<br/>
                ${String(p.occurred_at)} (${String(p.depth_km)})
              </div>`
            )
            .addTo(map);
        });
        map.on("mouseenter", "bmkg-quakes-point", () => {
          map.getCanvas().style.cursor = "pointer";
        });
        map.on("mouseleave", "bmkg-quakes-point", () => {
          map.getCanvas().style.cursor = "";
        });
      }

      if (map.getSource("nasa-firms-hotspots")) {
        (map.getSource("nasa-firms-hotspots") as maplibregl.GeoJSONSource).setData(firmsGeoJson);
      } else {
        map.addSource("nasa-firms-hotspots", { type: "geojson", data: firmsGeoJson });
        map.addLayer({
          id: "nasa-firms-points",
          type: "symbol",
          source: "nasa-firms-hotspots",
          layout: {
            "icon-image": "hotspot-marker",
            "icon-size": 0.78,
            "icon-allow-overlap": true
          }
        });
        map.on("click", "nasa-firms-points", (event) => {
          const f = event.features?.[0];
          if (!f || f.geometry.type !== "Point") return;
          const p = f.properties ?? {};
          const tempC = (Number(p.bright_ti4_k ?? 273.15) - 273.15).toFixed(1);
          const timeRaw = String(p.acq_time ?? "").padStart(4, "0");
          const timeFmt = `${timeRaw.slice(0, 2)}:${timeRaw.slice(2, 4)} UTC`;
          new maplibregl.Popup({ offset: 10 })
            .setLngLat(f.geometry.coordinates as [number, number])
            .setHTML(
              `<div style="color:#0F172A;font-size:12px;">
                <strong>Titik Panas Termal</strong><br/>
                Suhu Termal: ${tempC} &deg;C<br/>
                Daya Radiasi: ${String(p.frp_mw)} MW<br/>
                Waktu: ${String(p.acq_date)} ${timeFmt}
              </div>`
            )
            .addTo(map);
        });
        map.on("mouseenter", "nasa-firms-points", () => {
          map.getCanvas().style.cursor = "pointer";
        });
        map.on("mouseleave", "nasa-firms-points", () => {
          map.getCanvas().style.cursor = "";
        });
      }

      if (map.getSource("recommended-shelters")) {
        (map.getSource("recommended-shelters") as maplibregl.GeoJSONSource).setData(
          recSheltersGeoJson
        );
      } else {
        map.addSource("recommended-shelters", { type: "geojson", data: recSheltersGeoJson });
        map.addLayer({
          id: "recommended-shelters-points",
          type: "symbol",
          source: "recommended-shelters",
          layout: {
            "icon-image": "shelter-marker",
            "icon-size": 1.0,
            "icon-allow-overlap": true
          }
        });
        map.on("click", "recommended-shelters-points", (event) => {
          const f = event.features?.[0];
          if (!f || f.geometry.type !== "Point") return;
          const p = f.properties ?? {};
          new maplibregl.Popup({ offset: 10 })
            .setLngLat(f.geometry.coordinates as [number, number])
            .setHTML(
              `<div style="color:#0F172A;font-size:12px;">
                <strong>${String(p.place_name)}</strong><br/>
                Jalan: ${String(p.road_name)}<br/>
                Jarak dari puncak: ${String(p.distance_from_summit_km)} km<br/>
                Estimasi tampung: ${String(p.suggested_capacity)} jiwa
              </div>`
            )
            .addTo(map);
        });
        map.on("mouseenter", "recommended-shelters-points", () => {
          map.getCanvas().style.cursor = "pointer";
        });
        map.on("mouseleave", "recommended-shelters-points", () => {
          map.getCanvas().style.cursor = "";
        });
      }

      if (map.getSource("magma-volcanoes")) {
        (map.getSource("magma-volcanoes") as maplibregl.GeoJSONSource).setData(volcanoesGeoJson);
      } else {
        map.addSource("magma-volcanoes", { type: "geojson", data: volcanoesGeoJson });
        map.addLayer({
          id: "magma-volcanoes-point",
          type: "symbol",
          source: "magma-volcanoes",
          layout: {
            "icon-image": [
              "match",
              ["get", "alert_rank"],
              4, "volcano-lvl-4",
              3, "volcano-lvl-3",
              2, "volcano-lvl-2",
              "volcano-lvl-1"
            ],
            "icon-size": ["case", ["==", ["get", "is_selected"], true], 1.25, 0.85],
            "icon-allow-overlap": true
          }
        });

        map.on("click", "magma-volcanoes-point", (event) => {
          const f = event.features?.[0];
          if (!f) return;
          const code = String(f.properties?.volcano_code ?? "");
          if (code) onSelectRef.current(code);
        });
        map.on("mouseenter", "magma-volcanoes-point", () => {
          map.getCanvas().style.cursor = "pointer";
        });
        map.on("mouseleave", "magma-volcanoes-point", () => {
          map.getCanvas().style.cursor = "";
        });
      }

      const topOrder = [
        "blocked-evac-route-line",
        "live-evac-route-casing",
        "live-evac-route-line",
        "picked-origin-point",
        "live-dest-point",
        "recommended-shelters-points",
        "magma-volcanoes-point"
      ];
      for (const layerId of topOrder) {
        if (map.getLayer(layerId)) {
          map.moveLayer(layerId);
        }
      }
    };

    if (mapLoadedRef.current) {
      syncLayers();
    } else {
      map.once("load", () => {
        mapLoadedRef.current = true;
        syncLayers();
      });
    }

    if (liveRouteGeoJson?.features?.length) {
      const geom = liveRouteGeoJson.features[0].geometry;
      if (geom.type === "LineString" && geom.coordinates.length > 1) {
        const bounds = new maplibregl.LngLatBounds(
          geom.coordinates[0] as [number, number],
          geom.coordinates[0] as [number, number]
        );
        for (const coord of geom.coordinates) {
          bounds.extend(coord as [number, number]);
        }
        map.fitBounds(bounds, {
          padding: { top: 90, bottom: 90, left: 420, right: 60 },
          maxZoom: 13.5,
          duration: 700
        });
      }
    }
  }, [
    volcanoes,
    selectedVolcanoCode,
    selectedCenter,
    pickedOrigin,
    liveRouteGeoJson,
    blockedRouteGeoJson,
    liveDestCoords,
    recommendedSites,
    studyArea,
    activeRouteEdgeIds,
    blockedEdgeIds,
    hazardRadiusKm,
    showImpactSim,
    bmkg,
    weather,
    firms,
    wmsLayer
  ]);

  useEffect(() => {
    const map = mapRef.current;
    if (!map) return;
    map.getCanvas().style.cursor = pickOriginMode ? "crosshair" : "";
  }, [pickOriginMode]);

  useEffect(() => {
    const map = mapRef.current;
    if (!map || !map.isStyleLoaded()) return;
    const isSat = basemapMode === "satellite";
    if (map.getLayer("satellite-basemap")) {
      map.setLayoutProperty("satellite-basemap", "visibility", isSat ? "visible" : "none");
    }
    if (map.getLayer("satellite-labels-layer")) {
      map.setLayoutProperty("satellite-labels-layer", "visibility", isSat ? "visible" : "none");
    }
    if (map.getLayer("osm-basemap")) {
      map.setLayoutProperty("osm-basemap", "visibility", isSat ? "none" : "visible");
    }
  }, [basemapMode]);

  useEffect(() => {
    const canvas = windCanvasRef.current;
    const map = mapRef.current;
    if (!canvas) return;
    const ctx = canvas.getContext("2d");
    if (!ctx) return;

    const windDeg = weather && !weather.is_fallback ? weather.wind_direction_deg : null;
    const windSpeedKmh = weather && !weather.is_fallback ? weather.wind_speed_kmh : 0;

    if (!selectedCenter || windDeg == null) {
      ctx.clearRect(0, 0, canvas.width, canvas.height);
      return;
    }

    const downwindRad = (((windDeg + 180) % 360) * Math.PI) / 180;
    const speedPx = Math.min(3.4, Math.max(0.9, (windSpeedKmh || 4) * 0.16));

    type Particle = {
      dist: number;
      angleOffset: number;
      maxDist: number;
      len: number;
      alpha: number;
    };

    const particles: Particle[] = Array.from({ length: 44 }, (_, i) => ({
      dist: (i / 44) * 210,
      angleOffset: ((Math.random() - 0.5) * 76 * Math.PI) / 180,
      maxDist: 140 + Math.random() * 90,
      len: 14 + Math.random() * 14,
      alpha: 0.45 + Math.random() * 0.45
    }));

    let rafId = 0;

    const renderFrame = () => {
      const parent = canvas.parentElement;
      if (parent && (canvas.width !== parent.clientWidth || canvas.height !== parent.clientHeight)) {
        canvas.width = parent.clientWidth;
        canvas.height = parent.clientHeight;
      }

      ctx.clearRect(0, 0, canvas.width, canvas.height);

      if (map) {
        const pt = map.project(selectedCenter);
        const zoomScale = Math.min(1.4, Math.max(0.45, (map.getZoom() - 7) / 4.5));

        for (const p of particles) {
          p.dist += speedPx;
          if (p.dist > p.maxDist) {
            p.dist = 4 + Math.random() * 14;
            p.angleOffset = ((Math.random() - 0.5) * 76 * Math.PI) / 180;
          }

          const theta = downwindRad + p.angleOffset;
          const vx = Math.sin(theta);
          const vy = -Math.cos(theta);

          const headDist = p.dist * zoomScale;
          const tailDist = Math.max(0, headDist - p.len * zoomScale);

          const x1 = pt.x + vx * tailDist;
          const y1 = pt.y + vy * tailDist;
          const x2 = pt.x + vx * headDist;
          const y2 = pt.y + vy * headDist;

          const fade = Math.sin((p.dist / p.maxDist) * Math.PI);
          const grad = ctx.createLinearGradient(x1, y1, x2, y2);
          grad.addColorStop(0, "rgba(186, 230, 253, 0)");
          grad.addColorStop(1, `rgba(224, 242, 254, ${(p.alpha * fade).toFixed(2)})`);

          ctx.strokeStyle = grad;
          ctx.lineWidth = 2;
          ctx.lineCap = "round";
          ctx.beginPath();
          ctx.moveTo(x1, y1);
          ctx.lineTo(x2, y2);
          ctx.stroke();
        }
      }

      rafId = window.requestAnimationFrame(renderFrame);
    };

    rafId = window.requestAnimationFrame(renderFrame);
    return () => window.cancelAnimationFrame(rafId);
  }, [selectedCenter, weather]);

  const resetIndonesiaView = () => {
    mapRef.current?.flyTo({ center: [117.5, -2.4], zoom: 4.3, duration: 800 });
  };

  return (
    <div className="map-stage">
      <div ref={containerRef} className="map-canvas" aria-label="Peta gunung api dan gempa Indonesia" />
      <canvas ref={windCanvasRef} className="wind-canvas" aria-hidden="true" />

      <div className="map-hud-bottom">
        <div className="hud-strip">
          <button type="button" className="btn-text" onClick={resetIndonesiaView}>
            Reset Peta
          </button>
          <button
            type="button"
            className="btn-text"
            onClick={() =>
              setBasemapMode((prev) => (prev === "satellite" ? "street" : "satellite"))
            }
          >
            {basemapMode === "satellite" ? "Satelit" : "Jalan"}
          </button>
          <select
            aria-label="Pilih lapisan zonasi PVMBG"
            value={wmsLayer}
            onChange={(e) => setWmsLayer(e.target.value)}
            style={{
              border: "none",
              background: "transparent",
              fontSize: 12,
              fontWeight: 600,
              color: wmsLayer !== "off" ? "var(--accent-teal)" : "var(--text-muted)",
              cursor: "pointer",
              outline: "none"
            }}
          >
            <option value="off">Zonasi: Mati</option>
            <option value="pmbgi:KRB_GA_2023_KSP">KRB Gunungapi</option>
            <option value="pmbgi:ga_rek">Zona Rekomendasi</option>
            <option value="pmbgi:zkgt_indonesia">Gerakan Tanah</option>
            <option value="pmbgi:krb_gempa_bumi_indonesia">KRB Gempa</option>
          </select>
          {weather && !weather.is_fallback ? (
            <span>
              Angin <strong>{weather.wind_speed_kmh} km/j</strong>
            </span>
          ) : null}
          {bmkg?.latest_quake ? (
            <span>
              Gempa <strong>M {bmkg.latest_quake.magnitude}</strong>
            </span>
          ) : null}
        </div>

        <div className="map-legend" aria-label="Legenda peta">
          <div className="legend-row">
            <svg width="14" height="14" viewBox="0 0 24 24" aria-hidden="true">
              <circle cx="12" cy="12" r="10" fill="#fff" stroke="#DC2626" strokeWidth="2.5" />
              <path d="M6 17 L10 9 L14 9 L18 17 Z" fill="#DC2626" />
            </svg>
            <span>Awas (IV)</span>
          </div>
          <div className="legend-row">
            <svg width="14" height="14" viewBox="0 0 24 24" aria-hidden="true">
              <circle cx="12" cy="12" r="10" fill="#fff" stroke="#EA580C" strokeWidth="2.5" />
              <path d="M6 17 L10 9 L14 9 L18 17 Z" fill="#EA580C" />
            </svg>
            <span>Siaga (III)</span>
          </div>
          <div className="legend-row">
            <svg width="14" height="14" viewBox="0 0 24 24" aria-hidden="true">
              <circle cx="12" cy="12" r="10" fill="#fff" stroke="#D97706" strokeWidth="2.5" />
              <path d="M6 17 L10 9 L14 9 L18 17 Z" fill="#D97706" />
            </svg>
            <span>Waspada (II)</span>
          </div>
          <div className="legend-row">
            <svg width="14" height="14" viewBox="0 0 24 24" aria-hidden="true">
              <circle cx="12" cy="12" r="10" fill="#fff" stroke="#0F766E" strokeWidth="2.5" />
              <path d="M6 17 L10 9 L14 9 L18 17 Z" fill="#0F766E" />
            </svg>
            <span>Normal (I)</span>
          </div>
          <div className="legend-row">
            <svg width="14" height="14" viewBox="0 0 24 24" aria-hidden="true">
              <circle cx="12" cy="12" r="9" fill="none" stroke="#2563EB" strokeWidth="2" />
              <path d="M12 7 L17 12 L12 17 L7 12 Z" fill="#2563EB" />
            </svg>
            <span>Gempa</span>
          </div>
          <div className="legend-row">
            <svg width="14" height="14" viewBox="0 0 24 24" aria-hidden="true">
              <circle cx="12" cy="12" r="9" fill="rgba(239,68,68,0.2)" stroke="#EF4444" strokeWidth="2" />
              <path d="M12 6 L16 16 L12 13 L8 16 Z" fill="#F97316" />
            </svg>
            <span>Hotspot</span>
          </div>
          <div className="legend-row">
            <svg width="14" height="14" viewBox="0 0 24 24" aria-hidden="true">
              <circle cx="12" cy="12" r="10" fill="#10B981" stroke="#fff" strokeWidth="2" />
            </svg>
            <span>Titik Aman</span>
          </div>
        </div>
      </div>
    </div>
  );
}
