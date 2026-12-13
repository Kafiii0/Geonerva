import { useCallback, useEffect, useMemo, useState } from "react";
import { LandingPage } from "./components/LandingPage";
import { MerapiMap } from "./components/MerapiMap";
import type {
  BmkgEarthquakeResponse,
  LiveRouteResponse,
  LocationAwarenessResponse,
  MagmaFeedResponse,
  MagmaStatus,
  MerapiWeatherResponse,
  NasaFirmsResponse,
  RiskSummaryResponse,
  ShelterRecommendResponse,
  StudyAreaSummary,
  VolcanoDirectoryItem,
  VolcanoDirectoryResponse
} from "./types";

const API_BASE = (import.meta.env.VITE_API_BASE_URL as string | undefined) ?? "";

type SidebarTab = "status" | "route_shadow" | "shelter" | "risk";

function formatPeriodShort(raw: string): string {
  const idx = raw.toLowerCase().indexOf("periode");
  if (idx !== -1) {
    return raw.slice(idx).replace(/^periode\s*/i, "Periode ");
  }
  return raw.replace(/^Laporan Aktivitas Gunung Api\s*-\s*/i, "");
}

function formatFetchedTime(iso: string): string {
  const d = new Date(iso);
  if (Number.isNaN(d.getTime())) return iso;
  return d.toLocaleString("id-ID", {
    day: "2-digit",
    month: "short",
    year: "numeric",
    hour: "2-digit",
    minute: "2-digit"
  });
}

function formatFeedTimeShort(raw: string): string {
  const m = raw.match(/(\d{4}-\d{2}-\d{2})\s+(\d{2}:\d{2})/);
  if (m) {
    const [, datePart, timePart] = m;
    const [, mm, dd] = datePart.split("-");
    return `${dd}/${mm} ${timePart}`;
  }
  return raw;
}

function formatFeedTitle(raw: string): string {
  const trimmed = raw.trim();
  const letters = trimmed.replace(/[^a-zA-Z]/g, "");
  const upperCount = (trimmed.match(/[A-Z]/g) ?? []).length;
  if (letters.length > 8 && upperCount / letters.length > 0.7) {
    return trimmed
      .toLowerCase()
      .replace(/(^|\s|-)\S/g, (ch) => ch.toUpperCase());
  }
  return trimmed;
}

function vonaColor(code: string): string {
  const upper = code.toUpperCase();
  if (upper.includes("RED")) return "var(--accent-red)";
  if (upper.includes("ORANGE")) return "var(--accent-orange)";
  if (upper.includes("YELLOW")) return "var(--accent-gold)";
  return "var(--accent-teal)";
}

function extractVisualMetrics(summary: string, climatology?: string | null) {
  const plumeMatch = summary.match(/tinggi\s+(?:sekitar\s+)?([\d.,\-–]+\s*meter(?:\s+dari\s+puncak)?)/i);
  const plumeHeight = plumeMatch
    ? plumeMatch[1]
    : /asap kawah\s+tidak\s+teramati/i.test(summary)
      ? "Tidak teramati"
      : "-";

  const clim = climatology ?? "";
  const tempMatch = clim.match(/suhu\s+udara\s+sekitar\s+([\d.,\-–]+\s*°?\s*C)/i);
  const humMatch = clim.match(/kelembaban\s+([\d.,\-–]+\s*%)/i);
  const pressMatch = clim.match(/tekanan\s+udara\s+([\d.,\-–]+\s*mmHg)/i);

  return {
    plumeHeight,
    temperature: tempMatch ? tempMatch[1] : "-",
    humidity: humMatch ? humMatch[1] : "-",
    pressure: pressMatch ? pressMatch[1] : "-"
  };
}

function parseSeismicChartData(items: string[]): { label: string; count: number; isEruption: boolean }[] {
  const out: { label: string; count: number; isEruption: boolean }[] = [];
  for (const item of items) {
    const m = item.match(/(\d+)\s+kali\s+(?:gempa\s+)?([^,\n]+?)(?:\s+dengan|\s+amplitudo|\s*$)/i);
    if (m) {
      const count = Number(m[1]);
      const rawLabel = m[2].trim();
      if (count > 0 && rawLabel) {
        out.push({
          label: rawLabel,
          count,
          isEruption: /letusan|erupsi|awan panas/i.test(rawLabel)
        });
      }
    }
  }
  return out;
}

function pickActionableRecommendations(recs: string[]): string[] {
  const boilerplateMarkers = [
    "tetap tenang",
    "tidak terpancing isu",
    "dapat memantau perkembangan",
    "diunduh di google play"
  ];
  const core = recs.filter(
    (r) => !boilerplateMarkers.some((m) => r.toLowerCase().includes(m))
  );
  return core.length > 0 ? core : recs.slice(0, 1);
}

function extractLocalBpbd(recs: string[], province: string): string {
  for (const r of recs) {
    const m = r.match(/(?:BPBD|Badan Penanggulangan Bencana Daerah)\s+(?:Kabupaten|Kota|Provinsi)?\s*[A-Za-z\s]{3,35}/i);
    if (m) {
      return m[0].replace(/Badan Penanggulangan Bencana Daerah/i, "BPBD").trim().replace(/[.,]+$/, "");
    }
  }
  return province ? `BPBD ${province}` : "BPBD Setempat";
}

function haversineKm(lat1: number, lon1: number, lat2: number, lon2: number): number {
  const r = 6371.0;
  const toRad = (d: number) => (d * Math.PI) / 180;
  const dLat = toRad(lat2 - lat1);
  const dLon = toRad(lon2 - lon1);
  const a =
    Math.sin(dLat / 2) ** 2 +
    Math.cos(toRad(lat1)) * Math.cos(toRad(lat2)) * Math.sin(dLon / 2) ** 2;
  return Math.round(2 * r * Math.atan2(Math.sqrt(a), Math.sqrt(1 - a)));
}

export function App() {
  const [showLanding, setShowLanding] = useState<boolean>(true);
  const [activeTab, setActiveTab] = useState<SidebarTab>("status");
  const [drawerOpen, setDrawerOpen] = useState<boolean>(true);
  const [directory, setDirectory] = useState<VolcanoDirectoryResponse | null>(null);
  const [selectedCode, setSelectedCode] = useState<string>("");
  const [searchQuery, setSearchQuery] = useState<string>("");
  const [flyTrigger, setFlyTrigger] = useState<number>(0);
  const [showFullReport, setShowFullReport] = useState<boolean>(false);

  const [magma, setMagma] = useState<MagmaStatus | null>(null);
  const [studyArea, setStudyArea] = useState<StudyAreaSummary | null>(null);
  const [riskSummary, setRiskSummary] = useState<RiskSummaryResponse | null>(null);
  const [bmkg, setBmkg] = useState<BmkgEarthquakeResponse | null>(null);
  const [weather, setWeather] = useState<MerapiWeatherResponse | null>(null);
  const [firms, setFirms] = useState<NasaFirmsResponse | null>(null);
  const [magmaFeed, setMagmaFeed] = useState<MagmaFeedResponse | null>(null);
  const [locationAwareness, setLocationAwareness] = useState<LocationAwarenessResponse | null>(null);
  const [loading, setLoading] = useState<boolean>(true);
  const [detailLoading, setDetailLoading] = useState<boolean>(false);
  const [refreshing, setRefreshing] = useState<boolean>(false);
  const [error, setError] = useState<string | null>(null);
  const [showRingkasan, setShowRingkasan] = useState<boolean>(false);
  const [showImpactSim, setShowImpactSim] = useState<boolean>(false);
  const [showFeedDetail, setShowFeedDetail] = useState<boolean>(false);
  const [volcanoDetailTab, setVolcanoDetailTab] = useState<
    "ringkasan" | "rekomendasi" | "visual" | "kegempaan"
  >("ringkasan");
  const [photoModalOpen, setPhotoModalOpen] = useState<boolean>(false);

  const [pickOriginMode, setPickOriginMode] = useState<boolean>(false);
  const [pickedOrigin, setPickedOrigin] = useState<[number, number] | null>(null);
  const [liveRoute, setLiveRoute] = useState<LiveRouteResponse | null>(null);
  const [shadowRoute, setShadowRoute] = useState<LiveRouteResponse | null>(null);
  const [shadowLoading, setShadowLoading] = useState<boolean>(false);
  const [routeLoading, setRouteLoading] = useState<boolean>(false);

  const [estimatedEvacuees, setEstimatedEvacuees] = useState<number>(1000);
  const [shelterRec, setShelterRec] = useState<ShelterRecommendResponse | null>(null);
  const [shelterLoading, setShelterLoading] = useState<boolean>(false);

  const filteredVolcanoes = useMemo(() => {
    const list = directory?.volcanoes ?? [];
    const q = searchQuery.trim().toLowerCase();
    if (!q) return list;
    return list.filter(
      (v) =>
        v.volcano_name.toLowerCase().includes(q) ||
        v.province.toLowerCase().includes(q) ||
        v.alert_level.toLowerCase().includes(q)
    );
  }, [directory, searchQuery]);

  const selectedVolcanoItem: VolcanoDirectoryItem | null = useMemo(() => {
    if (!selectedCode) return null;
    return directory?.volcanoes.find((v) => v.volcano_code === selectedCode) ?? null;
  }, [directory, selectedCode]);

  const selectedCenter: [number, number] | null = useMemo(() => {
    if (!selectedCode) return null;
    if (magma && magma.volcano_code === selectedCode && magma.longitude != null && magma.latitude != null) {
      return [magma.longitude, magma.latitude];
    }
    if (selectedVolcanoItem?.longitude != null && selectedVolcanoItem?.latitude != null) {
      return [selectedVolcanoItem.longitude, selectedVolcanoItem.latitude];
    }
    return null;
  }, [selectedCode, magma, selectedVolcanoItem]);

  const loadVolcanoWorkspace = useCallback(async (code: string, force = false) => {
    if (!code) return;
    setDetailLoading(true);
    setError(null);
    setLiveRoute(null);
    setShadowRoute(null);
    setLocationAwareness(null);
    setPickedOrigin(null);
    setPickOriginMode(false);
    setShelterRec(null);
    setVolcanoDetailTab("ringkasan");
    setShowImpactSim(false);

    try {
      const magmaRes = await fetch(
        `${API_BASE}/api/magma/latest?volcano_code=${encodeURIComponent(code)}&force_refresh=${String(force)}`
      );

      if (magmaRes.ok) {
        const magmaData = (await magmaRes.json()) as MagmaStatus;
        setMagma(magmaData);
        if (magmaData.latitude != null && magmaData.longitude != null) {
          const [wRes, fRes, rRes] = await Promise.all([
            fetch(`${API_BASE}/api/external/weather?lat=${magmaData.latitude}&lon=${magmaData.longitude}`),
            fetch(`${API_BASE}/api/external/firms?lat=${magmaData.latitude}&lon=${magmaData.longitude}&radius_km=25`),
            fetch(`${API_BASE}/api/risk/summary?volcano_code=${encodeURIComponent(code)}`)
          ]);
          if (wRes.ok) {
            setWeather((await wRes.json()) as MerapiWeatherResponse);
          }
          if (fRes.ok) {
            setFirms((await fRes.json()) as NasaFirmsResponse);
          }
          if (rRes.ok) {
            setRiskSummary((await rRes.json()) as RiskSummaryResponse);
          }
        } else {
          const rRes = await fetch(`${API_BASE}/api/risk/summary?volcano_code=${encodeURIComponent(code)}`);
          if (rRes.ok) {
            setRiskSummary((await rRes.json()) as RiskSummaryResponse);
          }
        }
      }
    } catch {
      setError("Gagal memuat data gunung api.");
    } finally {
      setDetailLoading(false);
    }
  }, []);

  const loadInitialData = useCallback(async () => {
    setError(null);
    try {
      const [dirRes, riskRes, bmkgRes, firmsRes, feedRes] = await Promise.all([
        fetch(`${API_BASE}/api/magma/volcanoes`),
        fetch(`${API_BASE}/api/risk/summary`),
        fetch(`${API_BASE}/api/external/bmkg`),
        fetch(`${API_BASE}/api/external/firms`),
        fetch(`${API_BASE}/api/magma/feed`)
      ]);

      if (dirRes.ok) setDirectory((await dirRes.json()) as VolcanoDirectoryResponse);
      if (riskRes.ok) setRiskSummary((await riskRes.json()) as RiskSummaryResponse);
      if (bmkgRes.ok) setBmkg((await bmkgRes.json()) as BmkgEarthquakeResponse);
      if (firmsRes.ok) setFirms((await firmsRes.json()) as NasaFirmsResponse);
      if (feedRes.ok) setMagmaFeed((await feedRes.json()) as MagmaFeedResponse);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Gagal menghubungi server.");
    } finally {
      setLoading(false);
    }
  }, []);

  const handleSelectVolcano = (code: string) => {
    if (!code) return;
    setSelectedCode(code);
    setActiveTab("status");
    setMagma(null);
    setWeather(null);
    setShowFullReport(false);
    setShowRingkasan(false);
    setPhotoModalOpen(false);
    setDrawerOpen(true);
    setFlyTrigger((n) => n + 1);
    void loadVolcanoWorkspace(code);
  };

  const handleClearVolcano = () => {
    setSelectedCode("");
    setMagma(null);
    setWeather(null);
    setShowFullReport(false);
    setShowRingkasan(false);
    setPhotoModalOpen(false);
    setLiveRoute(null);
    setShadowRoute(null);
    setLocationAwareness(null);
    setPickedOrigin(null);
    setPickOriginMode(false);
    setShelterRec(null);
    setVolcanoDetailTab("ringkasan");
    setShowImpactSim(false);
  };

  const handleRefreshAll = async () => {
    setRefreshing(true);
    setError(null);
    try {
      const [dirRes, bmkgRes, feedRes] = await Promise.all([
        fetch(`${API_BASE}/api/magma/volcanoes?force_refresh=true`),
        fetch(`${API_BASE}/api/external/bmkg?force_refresh=true`),
        fetch(`${API_BASE}/api/magma/feed?force_refresh=true`)
      ]);
      if (dirRes.ok) setDirectory((await dirRes.json()) as VolcanoDirectoryResponse);
      if (bmkgRes.ok) setBmkg((await bmkgRes.json()) as BmkgEarthquakeResponse);
      if (feedRes.ok) setMagmaFeed((await feedRes.json()) as MagmaFeedResponse);
      if (selectedCode) {
        await loadVolcanoWorkspace(selectedCode, true);
      }
    } catch (err) {
      setError(err instanceof Error ? err.message : "Gagal menyegarkan data.");
    } finally {
      setRefreshing(false);
    }
  };

  const ensureRecommendedShelters = useCallback(async () => {
    if (!selectedCode) return null;
    if (shelterRec && shelterRec.volcano_code === selectedCode && shelterRec.sites.length > 0) {
      return shelterRec;
    }
    setShelterLoading(true);
    try {
      const res = await fetch(`${API_BASE}/api/shelters/recommend`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          volcano_code: selectedCode,
          estimated_evacuees: estimatedEvacuees
        })
      });
      if (!res.ok) return null;
      const data = (await res.json()) as ShelterRecommendResponse;
      setShelterRec(data);
      return data;
    } catch {
      return null;
    } finally {
      setShelterLoading(false);
    }
  }, [selectedCode, shelterRec, estimatedEvacuees]);

  const handleComputeLiveRoute = async (originCoords?: [number, number]) => {
    const activeOrigin = originCoords ?? pickedOrigin;
    if (!selectedCode || !activeOrigin) return;
    setRouteLoading(true);
    setShadowRoute(null);
    setError(null);
    try {
      const rec = await ensureRecommendedShelters();
      const destinations = (rec?.sites ?? []).map((s) => ({
        lat: s.latitude,
        lon: s.longitude,
        label: `${s.place_name} (${s.road_name})`
      }));
      const [response, locRes] = await Promise.all([
        fetch(`${API_BASE}/api/route/live`, {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify({
            volcano_code: selectedCode,
            origin_lon: activeOrigin[0],
            origin_lat: activeOrigin[1],
            destinations
          })
        }),
        fetch(
          `${API_BASE}/api/magma/location-awareness?lat=${activeOrigin[1]}&lon=${activeOrigin[0]}`
        )
      ]);
      if (locRes.ok) {
        setLocationAwareness((await locRes.json()) as LocationAwarenessResponse);
      }
      if (!response.ok) {
        const errBody = await response.json().catch(() => ({}));
        throw new Error(errBody.detail ?? "Gagal menghitung rute evakuasi.");
      }
      setLiveRoute((await response.json()) as LiveRouteResponse);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Gagal menghitung rute evakuasi.");
    } finally {
      setRouteLoading(false);
    }
  };

  const handlePickSlopeOrigin = () => {
    if (!selectedCenter) return;
    const [lon, lat] = selectedCenter;
    const offsetLat = lat - 0.036;
    const coords: [number, number] = [lon, offsetLat];
    setPickedOrigin(coords);
    setPickOriginMode(false);
    void handleComputeLiveRoute(coords);
  };

  const handleMapOriginPicked = (coords: [number, number]) => {
    setPickedOrigin(coords);
    setPickOriginMode(false);
    void handleComputeLiveRoute(coords);
  };

  const handleToggleShadowRoute = async () => {
    if (shadowRoute) {
      setShadowRoute(null);
      return;
    }
    if (!selectedCode || !pickedOrigin || !liveRoute?.feasible) return;
    setShadowLoading(true);
    setError(null);
    try {
      const rec = await ensureRecommendedShelters();
      const destinations = (rec?.sites ?? []).map((s) => ({
        lat: s.latitude,
        lon: s.longitude,
        label: `${s.place_name} (${s.road_name})`
      }));
      const res = await fetch(`${API_BASE}/api/route/live`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          volcano_code: selectedCode,
          origin_lon: pickedOrigin[0],
          origin_lat: pickedOrigin[1],
          destinations,
          exclude_destinations: [liveRoute.destination_label]
        })
      });
      if (!res.ok) throw new Error("Gagal menghitung jalur alternatif.");
      setShadowRoute((await res.json()) as LiveRouteResponse);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Gagal simulasi jalur terputus.");
    } finally {
      setShadowLoading(false);
    }
  };

  const handleRecommendShelters = async () => {
    if (!selectedCode) return;
    setShelterLoading(true);
    setError(null);
    try {
      const res = await fetch(`${API_BASE}/api/shelters/recommend`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          volcano_code: selectedCode,
          estimated_evacuees: estimatedEvacuees
        })
      });
      if (!res.ok) {
        const errBody = await res.json().catch(() => ({}));
        throw new Error(errBody.detail ?? "Gagal mencari rekomendasi lokasi barak.");
      }
      setShelterRec((await res.json()) as ShelterRecommendResponse);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Gagal mencari rekomendasi lokasi barak.");
    } finally {
      setShelterLoading(false);
    }
  };

  const selectTab = (tab: SidebarTab) => {
    setActiveTab(tab);
    setDrawerOpen(true);
    if (tab !== "route_shadow") {
      setPickOriginMode(false);
    } else if (selectedCode) {
      void ensureRecommendedShelters();
    }
  };

  useEffect(() => {
    void loadInitialData();
  }, [loadInitialData]);

  if (showLanding) {
    return (
      <LandingPage
        directory={directory}
        onEnterApp={() => setShowLanding(false)}
      />
    );
  }

  return (
    <div className="command-viewport">
      <MerapiMap
        volcanoes={directory?.volcanoes ?? []}
        selectedVolcanoCode={selectedCode}
        selectedCenter={selectedCenter}
        onSelectVolcano={handleSelectVolcano}
        pickOriginMode={pickOriginMode}
        pickedOrigin={pickedOrigin}
        onPickOrigin={handleMapOriginPicked}
        liveRouteGeoJson={
          shadowRoute
            ? shadowRoute.feasible
              ? shadowRoute.route_geojson
              : null
            : liveRoute?.feasible
              ? liveRoute.route_geojson
              : null
        }
        blockedRouteGeoJson={shadowRoute && liveRoute?.feasible ? liveRoute.route_geojson : null}
        liveDestCoords={
          shadowRoute
            ? shadowRoute.feasible
              ? shadowRoute.destination_coords
              : null
            : liveRoute?.feasible
              ? liveRoute.destination_coords
              : null
        }
        recommendedSites={shelterRec?.sites ?? []}
        studyArea={null}
        activeRouteEdgeIds={[]}
        blockedEdgeIds={[]}
        hazardRadiusKm={selectedCode ? magma?.hazard_radius_km ?? 5.0 : null}
        showImpactSim={Boolean(selectedCode) && showImpactSim}
        bmkg={bmkg}
        weather={weather}
        firms={firms}
        flyTrigger={flyTrigger}
      />

      <header className="command-bar">
        <div className="command-island command-brand">
          <h1
            className="brand-title"
            aria-label="GEONERVA"
            title="Kembali ke halaman utama"
            onClick={() => setShowLanding(true)}
            style={{
              display: "inline-flex",
              alignItems: "baseline",
              fontSize: 22,
              fontWeight: 800,
              letterSpacing: "-0.025em",
              lineHeight: 1,
              cursor: "pointer"
            }}
          >
            <span>GEONERV</span>
            <svg
              width="20"
              height="19"
              viewBox="0 0 26 22"
              fill="none"
              xmlns="http://www.w3.org/2000/svg"
              aria-hidden="true"
              style={{ marginLeft: -1, transform: "translateY(1.5px)" }}
            >
              <path
                d="M1 21L10.8 4H15.2L25 21H19.8L16.8 15.5L13 12.6L9.2 15.5L6.2 21H1Z"
                fill="#0F766E"
              />
              <path
                d="M10.4 17.5L13 15.2L15.6 17.5L17.2 21H8.8L10.4 17.5Z"
                fill="#0F172A"
                fillOpacity="0.18"
              />
              <path
                d="M11.3 2.4C12.1 1.1 13.9 1.1 14.7 2.4L15.4 3.8H10.6L11.3 2.4Z"
                fill="#EA580C"
              />
            </svg>
          </h1>
          <span className="brand-count">
            {selectedVolcanoItem
              ? selectedVolcanoItem.volcano_name
              : directory
                ? `${directory.total_count} Gunung`
                : "ID"}
          </span>
          <button
            type="button"
            className="icon-btn"
            onClick={() => setDrawerOpen((prev) => !prev)}
            title={drawerOpen ? "Sembunyikan panel" : "Tampilkan panel"}
            aria-label={drawerOpen ? "Sembunyikan panel" : "Tampilkan panel"}
          >
            <svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round">
              {drawerOpen ? (
                <path d="M15 18l-6-6 6-6" />
              ) : (
                <path d="M3 12h18M3 6h18M3 18h18" />
              )}
            </svg>
          </button>
        </div>

        <nav className="command-tabs" aria-label="Navigasi modul">
          <button
            type="button"
            className={`tab-pill ${activeTab === "status" ? "active" : ""}`}
            onClick={() => selectTab("status")}
          >
            Gunung Api
          </button>
          <button
            type="button"
            className={`tab-pill ${activeTab === "route_shadow" ? "active" : ""}`}
            onClick={() => selectTab("route_shadow")}
          >
            Rute Evakuasi
          </button>
          <button
            type="button"
            className={`tab-pill ${activeTab === "shelter" ? "active" : ""}`}
            onClick={() => selectTab("shelter")}
          >
            Barak
          </button>
          <button
            type="button"
            className={`tab-pill ${activeTab === "risk" ? "active" : ""}`}
            onClick={() => selectTab("risk")}
          >
            Kerentanan
          </button>
        </nav>

        <div className="command-island command-status">
          {directory ? (
            <>
              <span className="stat-chip">
                <span className="stat-dot siaga" />
                Siaga {directory.counts_by_level["Level III"] ?? 0}
              </span>
              <span className="stat-chip">
                <span className="stat-dot waspada" />
                Waspada {directory.counts_by_level["Level II"] ?? 0}
              </span>
            </>
          ) : null}
          <button
            type="button"
            className="icon-btn"
            onClick={handleRefreshAll}
            disabled={refreshing || loading}
            title="Muat ulang data"
            aria-label="Muat ulang data"
          >
            <svg width="15" height="15" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2.2" strokeLinecap="round" strokeLinejoin="round">
              <path d="M21 12a9 9 0 1 1-9-9c2.52 0 4.93 1 6.74 2.74L21 8" />
              <path d="M21 3v5h-5" />
            </svg>
          </button>
        </div>
      </header>

      {drawerOpen ? (
        <aside className="floating-drawer" aria-label="Panel operasional">
          <div className="drawer-scroll">
            {error ? (
              <div className="error-strip" role="alert">
                {error}
              </div>
            ) : null}

            {activeTab === "status" ? (
              <>
                {selectedCode && detailLoading && !magma ? (
                  <section className="section-block">
                    <div className="section-header">
                      <div style={{ display: "flex", alignItems: "center", gap: 6 }}>
                        <button
                          type="button"
                          className="icon-btn"
                          onClick={handleClearVolcano}
                          title="Kembali ke daftar gunung"
                          aria-label="Kembali ke daftar gunung"
                        >
                          <svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2.2" strokeLinecap="round" strokeLinejoin="round">
                            <path d="M19 12H5" />
                            <path d="m12 19-7-7 7-7" />
                          </svg>
                        </button>
                        <h2 className="section-title">
                          {selectedVolcanoItem?.volcano_name ?? selectedCode}
                        </h2>
                      </div>
                    </div>
                    <p className="summary-text" style={{ marginTop: 6, color: "var(--text-muted)" }}>
                      Memuat data gunung api...
                    </p>
                  </section>
                ) : null}
                {selectedCode && magma ? (
                  <section className="section-block" aria-labelledby="magma-heading">
                    <div className="section-header">
                      <div style={{ display: "flex", alignItems: "center", gap: 6 }}>
                        <button
                          type="button"
                          className="icon-btn"
                          onClick={handleClearVolcano}
                          title="Kembali ke daftar gunung"
                          aria-label="Kembali ke daftar gunung"
                        >
                          <svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2.2" strokeLinecap="round" strokeLinejoin="round">
                            <path d="M19 12H5" />
                            <path d="m12 19-7-7 7-7" />
                          </svg>
                        </button>
                        <h2 id="magma-heading" className="section-title">
                          {magma.volcano_name}
                        </h2>
                      </div>
                      <button
                        type="button"
                        className="btn-text"
                        onClick={() => setShowRingkasan((prev) => !prev)}
                      >
                        {showRingkasan ? "Tutup" : "Ringkasan"}
                      </button>
                    </div>

                    {showRingkasan ? (
                      <div
                        style={{
                          marginBottom: 12,
                          padding: "10px 12px",
                          borderRadius: 8,
                          backgroundColor: "rgba(15, 23, 42, 0.04)",
                          border: "1px solid var(--hairline)",
                          fontSize: 12.5
                        }}
                      >
                        <div style={{ fontWeight: 700, marginBottom: 4 }}>Ringkasan Pengamatan</div>
                        <p style={{ margin: "0 0 8px 0", color: "var(--text-ice)" }}>
                          {magma.summary}
                        </p>
                        {magma.report_url ? (
                          <a
                            href={magma.report_url}
                            target="_blank"
                            rel="noreferrer"
                            className="btn-text"
                            style={{ textDecoration: "none", padding: 0 }}
                          >
                            Buka Sumber Resmi
                          </a>
                        ) : null}
                      </div>
                    ) : null}

                    {magma.photo_url ? (
                      <div className="photo-card" style={{ marginBottom: 10 }}>
                        <img
                          src={magma.photo_url}
                          alt={`Pengamatan visual ${magma.volcano_name}`}
                          className="photo-thumb"
                          onClick={() => setPhotoModalOpen(true)}
                          onError={(e) => {
                            const parent = e.currentTarget.parentElement;
                            if (parent) parent.style.display = "none";
                          }}
                        />
                        <button
                          type="button"
                          className="photo-expand-btn"
                          onClick={() => setPhotoModalOpen(true)}
                        >
                          Perbesar Foto
                        </button>
                      </div>
                    ) : null}

                    <div style={{ display: "flex", alignItems: "center", justifyContent: "space-between", gap: 8, marginBottom: 6 }}>
                      <div className={`alert-level rank-${magma.alert_rank}`} style={{ marginBottom: 0 }}>
                        {magma.alert_level}
                      </div>
                      <span style={{ fontSize: 11.5, color: "var(--text-muted)" }}>
                        {formatFetchedTime(magma.fetched_at)}
                        {magma.stale ? " (cache)" : ""}
                      </span>
                    </div>

                    {magma.reporter_name ? (
                      <div style={{ fontSize: 12, fontWeight: 600, color: "var(--accent-orange)", marginBottom: 8 }}>
                        {magma.reporter_name}
                      </div>
                    ) : null}

                    <div className="meta-info-grid">
                      <div className="meta-info-item">
                        <span className="meta-info-label">Lokasi</span>
                        <span className="meta-info-val">{magma.province || "-"}</span>
                      </div>
                      <div className="meta-info-item">
                        <span className="meta-info-label">Periode Laporan</span>
                        <span className="meta-info-val">
                          {magma.report_period ? formatPeriodShort(magma.report_period) : "-"}
                        </span>
                      </div>
                      <div className="meta-info-item">
                        <span className="meta-info-label">Koordinat</span>
                        <span className="meta-info-val">
                          {magma.latitude != null && magma.longitude != null
                            ? `${magma.latitude.toFixed(3)}, ${magma.longitude.toFixed(3)}`
                            : "-"}
                        </span>
                      </div>
                      <div className="meta-info-item">
                        <span className="meta-info-label">Ketinggian</span>
                        <span className="meta-info-val">
                          {magma.elevation_m != null ? `${Math.round(magma.elevation_m)} mdpl` : "-"}
                        </span>
                      </div>
                    </div>

                    <div className="detail-tabs" role="tablist" aria-label="Detail laporan gunung">
                      <button
                        type="button"
                        role="tab"
                        aria-selected={volcanoDetailTab === "ringkasan"}
                        className={`detail-tab ${volcanoDetailTab === "ringkasan" ? "active" : ""}`}
                        onClick={() => setVolcanoDetailTab("ringkasan")}
                      >
                        Ringkasan
                      </button>
                      <button
                        type="button"
                        role="tab"
                        aria-selected={volcanoDetailTab === "rekomendasi"}
                        className={`detail-tab ${volcanoDetailTab === "rekomendasi" ? "active" : ""}`}
                        onClick={() => setVolcanoDetailTab("rekomendasi")}
                      >
                        Rekomendasi
                      </button>
                      <button
                        type="button"
                        role="tab"
                        aria-selected={volcanoDetailTab === "visual"}
                        className={`detail-tab ${volcanoDetailTab === "visual" ? "active" : ""}`}
                        onClick={() => setVolcanoDetailTab("visual")}
                      >
                        Pengamatan Visual
                      </button>
                      <button
                        type="button"
                        role="tab"
                        aria-selected={volcanoDetailTab === "kegempaan"}
                        className={`detail-tab ${volcanoDetailTab === "kegempaan" ? "active" : ""}`}
                        onClick={() => setVolcanoDetailTab("kegempaan")}
                      >
                        Kegempaan
                      </button>
                    </div>

                    {volcanoDetailTab === "ringkasan" ? (
                      <>
                        <div className="metric-grid">
                          <div className="metric-cell">
                            <div className="metric-label">Radius Bahaya</div>
                            <div className="metric-val">
                              {magma.hazard_radius_km ? `${magma.hazard_radius_km} km` : "-"}
                            </div>
                          </div>
                          <div className="metric-cell">
                            <div className="metric-label">Angin / Hujan</div>
                            <div className="metric-val" style={{ fontSize: 12.5 }}>
                              {weather && !weather.is_fallback
                                ? `${weather.wind_speed_kmh} km/j ${weather.wind_direction_cardinal ?? ""} · ${weather.precipitation_mm} mm`
                                : "-"}
                            </div>
                          </div>
                          <div className="metric-cell">
                            <div className="metric-label">Gempa Terkini</div>
                            <div className="metric-val" style={{ fontSize: 12.5 }}>
                              {bmkg?.latest_quake
                                ? `M ${bmkg.latest_quake.magnitude}${magma.latitude != null &&
                                  magma.longitude != null &&
                                  bmkg.latest_quake.coordinates
                                  ? ` · ${haversineKm(
                                    magma.latitude,
                                    magma.longitude,
                                    bmkg.latest_quake.coordinates[0],
                                    bmkg.latest_quake.coordinates[1]
                                  )} km`
                                  : ""
                                }`
                                : "-"}
                            </div>
                          </div>
                          <div className="metric-cell">
                            <div className="metric-label">Hotspot Termal (25 km)</div>
                            <div className="metric-val" style={{ fontSize: 12.5 }}>
                              {firms?.configured
                                ? firms.nearby_count > 0
                                  ? `${firms.nearby_count} titik (${firms.max_frp_nearby_mw} MW)`
                                  : "0 titik"
                                : "-"}
                            </div>
                          </div>
                        </div>

                        {magma.recommendations.length > 0 ? (
                          <div className="action-callout" style={{ marginBottom: 10 }}>
                            <strong>Arahan Inti:</strong>{" "}
                            {pickActionableRecommendations(magma.recommendations)[0]}
                          </div>
                        ) : (
                          <p className="summary-text">{magma.summary}</p>
                        )}

                        <button
                          type="button"
                          className="drawer-toggle"
                          style={{
                            width: "100%",
                            marginBottom: showImpactSim ? 10 : 0,
                            borderColor: showImpactSim ? "var(--accent-orange)" : undefined,
                            color: showImpactSim ? "var(--accent-orange)" : undefined
                          }}
                          onClick={() => setShowImpactSim((prev) => !prev)}
                        >
                          {showImpactSim
                            ? "Tutup Simulasi Dampak"
                            : "Simulasi Perkiraan Dampak Zona"}
                        </button>

                        {showImpactSim ? (
                          (() => {
                            const r1 = Number(Math.max(1, magma.hazard_radius_km ?? 2).toFixed(1));
                            const r2 = Number((r1 * 2.2).toFixed(1));
                            const r3 = Number((r1 * 4.5).toFixed(1));
                            const windDir = weather && !weather.is_fallback && weather.wind_direction_cardinal
                              ? weather.wind_direction_cardinal
                              : "searah angin";
                            const rainMm = weather && !weather.is_fallback ? weather.precipitation_mm : 0;

                            return (
                              <div style={{ display: "flex", flexDirection: "column", gap: 8, marginBottom: 8 }}>
                                <div
                                  className="metric-cell"
                                  style={{ borderColor: "#fecaca", backgroundColor: "#fef2f2" }}
                                >
                                  <div className="item-head" style={{ marginBottom: 2 }}>
                                    <span style={{ color: "#b91c1c" }}>Zona Kritis (Tinggi)</span>
                                    <span style={{ color: "#b91c1c" }}>0 - {r1} km</span>
                                  </div>
                                  <div className="item-sub" style={{ color: "var(--text-ice)" }}>
                                    <strong>Terdampak:</strong> Lontaran batu pijar, aliran lava, awan panas, dan gas pekat.
                                  </div>
                                  <div className="item-sub" style={{ color: "#991b1b" }}>
                                    <strong>Rekomendasi:</strong> Zona steril; evakuasi penuh warga dan pendaki keluar area.
                                  </div>
                                </div>

                                <div
                                  className="metric-cell"
                                  style={{ borderColor: "#fed7aa", backgroundColor: "#fff7ed" }}
                                >
                                  <div className="item-head" style={{ marginBottom: 2 }}>
                                    <span style={{ color: "#c2410c" }}>Zona Menengah</span>
                                    <span style={{ color: "#c2410c" }}>{r1} - {r2} km</span>
                                  </div>
                                  <div className="item-sub" style={{ color: "var(--text-ice)" }}>
                                    <strong>Terdampak:</strong> Hujan abu lebat (dominan arah {windDir}) dan guguran lava di alur sungai.
                                  </div>
                                  <div className="item-sub" style={{ color: "#9a3412" }}>
                                    <strong>Rekomendasi:</strong> Pakai masker, tutup penampungan air, dan siaga evakuasi bila status naik.
                                  </div>
                                </div>

                                <div
                                  className="metric-cell"
                                  style={{ borderColor: "#fde68a", backgroundColor: "#fffbeb" }}
                                >
                                  <div className="item-head" style={{ marginBottom: 2 }}>
                                    <span style={{ color: "#b45309" }}>Zona Waspada (Luar)</span>
                                    <span style={{ color: "#b45309" }}>{r2} - {r3} km</span>
                                  </div>
                                  <div className="item-sub" style={{ color: "var(--text-ice)" }}>
                                    <strong>Terdampak:</strong> Abu tipis terbawa angin dan potensi lahar hujan di bantaran sungai (hujan: {rainMm} mm).
                                  </div>
                                  <div className="item-sub" style={{ color: "#92400e" }}>
                                    <strong>Rekomendasi:</strong> Hindari bantaran sungai berhulu puncak saat hujan dan pantau info BPBD.
                                  </div>
                                </div>

                                <p className="provenance-note" style={{ marginTop: 0 }}>
                                  Simulasi perkiraan dampak berdasarkan radius bahaya, arah angin, dan curah hujan (bukan status resmi PVMBG).
                                </p>
                              </div>
                            );
                          })()
                        ) : null}
                      </>
                    ) : null}

                    {volcanoDetailTab === "rekomendasi" ? (
                      magma.recommendations.length > 0 ? (
                        <ul className="rec-list" style={{ marginBottom: 10 }}>
                          {magma.recommendations.map((item, idx) => (
                            <li key={idx}>{item}</li>
                          ))}
                        </ul>
                      ) : (
                        <p className="summary-text">Belum ada rekomendasi khusus.</p>
                      )
                    ) : null}

                    {volcanoDetailTab === "visual" ? (
                      (() => {
                        const vm = extractVisualMetrics(magma.summary, magma.climatology_summary);
                        return (
                          <div>
                            <div className="detail-section-block">
                              <h3 className="detail-section-title">Visual</h3>
                              <p className="detail-section-body">{magma.summary || "-"}</p>
                            </div>
                            {magma.climatology_summary ? (
                              <div className="detail-section-block">
                                <h3 className="detail-section-title">Klimatologi dan Meteorologi</h3>
                                <p className="detail-section-body">{magma.climatology_summary}</p>
                              </div>
                            ) : null}
                            {magma.visual_other && magma.visual_other.toLowerCase() !== "nihil" ? (
                              <div className="detail-section-block">
                                <h3 className="detail-section-title">Keterangan Visual Lainnya</h3>
                                <p className="detail-section-body">{magma.visual_other}</p>
                              </div>
                            ) : null}
                            <div className="detail-section-block">
                              <h3 className="detail-section-title">Keterangan Lainnya</h3>
                              <div className="meta-info-grid" style={{ borderBottom: "none", paddingBottom: 0 }}>
                                <div className="meta-info-item">
                                  <span className="meta-info-label">Tinggi Asap</span>
                                  <span className="meta-info-val">{vm.plumeHeight}</span>
                                </div>
                                <div className="meta-info-item">
                                  <span className="meta-info-label">Suhu Udara</span>
                                  <span className="meta-info-val">{vm.temperature}</span>
                                </div>
                                <div className="meta-info-item">
                                  <span className="meta-info-label">Tekanan Udara</span>
                                  <span className="meta-info-val">{vm.pressure}</span>
                                </div>
                                <div className="meta-info-item">
                                  <span className="meta-info-label">Kelembaban</span>
                                  <span className="meta-info-val">{vm.humidity}</span>
                                </div>
                              </div>
                            </div>
                          </div>
                        );
                      })()
                    ) : null}

                    {volcanoDetailTab === "kegempaan" ? (
                      magma.seismic_items && magma.seismic_items.length > 0 ? (
                        (() => {
                          const chartRows = parseSeismicChartData(magma.seismic_items);
                          const maxCount = Math.max(1, ...chartRows.map((r) => r.count));
                          return (
                            <div>
                              {chartRows.length > 0 ? (
                                <div className="seismic-chart" aria-label="Grafik jumlah gempa vulkanik">
                                  {chartRows.map((row, idx) => (
                                    <div key={idx} className="seismic-bar-row">
                                      <span className="seismic-bar-label" title={row.label}>
                                        {row.label}
                                      </span>
                                      <div className="seismic-bar-track">
                                        <div
                                          className={`seismic-bar-fill ${row.isEruption ? "eruption" : ""}`}
                                          style={{ width: `${Math.max(8, Math.round((row.count / maxCount) * 100))}%` }}
                                        />
                                      </div>
                                      <span className="seismic-bar-count">{row.count}x</span>
                                    </div>
                                  ))}
                                </div>
                              ) : null}
                              <ul className="rec-list" style={{ marginBottom: 10 }}>
                                {magma.seismic_items.map((item, idx) => (
                                  <li key={idx}>{item}</li>
                                ))}
                              </ul>
                            </div>
                          );
                        })()
                      ) : (
                        <p className="summary-text">Data kegempaan vulkanik tidak tersedia pada laporan ini.</p>
                      )
                    ) : null}

                    <div className="emergency-strip">
                      <div className="form-label">
                        Kontak Darurat ({extractLocalBpbd(magma.recommendations, magma.province)})
                      </div>
                      <div className="emergency-chips">
                        <a href="tel:112" className="emergency-chip">
                          112 Darurat / BPBD
                        </a>
                        <a href="tel:117" className="emergency-chip">
                          117 BNPB
                        </a>
                        <a href="tel:115" className="emergency-chip">
                          115 Basarnas
                        </a>
                      </div>
                    </div>
                  </section>
                ) : null}

                {!selectedCode ? (
                  <>
                    {magmaFeed && (magmaFeed.ven || magmaFeed.vona || magmaFeed.ground_movement) ? (
                      <section className="section-block" aria-labelledby="feed-heading">
                        <div className="section-header">
                          <h2 id="feed-heading" className="section-title">
                            Pantauan Terkini
                          </h2>
                          {magmaFeed.ground_movement || magmaFeed.earthquake || magmaFeed.press_releases.length > 0 ? (
                            <button
                              type="button"
                              className="btn-text"
                              onClick={() => setShowFeedDetail((prev) => !prev)}
                            >
                              {showFeedDetail ? "Tutup" : "Kajian & Pers"}
                            </button>
                          ) : null}
                        </div>
                        {(magmaFeed.ven || magmaFeed.vona) ? (
                          <div className="metric-grid" style={{ marginBottom: showFeedDetail ? 10 : 0 }}>
                            <div className="metric-cell">
                              <div className="metric-label">Letusan (VEN)</div>
                              <div className="metric-val">
                                {magmaFeed.ven ? magmaFeed.ven.volcano_name : "-"}
                              </div>
                              {magmaFeed.ven ? (
                                <div className="item-sub">
                                  {formatFeedTimeShort(magmaFeed.ven.datetime_local)}
                                </div>
                              ) : null}
                            </div>
                            <div className="metric-cell">
                              <div className="metric-label">Penerbangan (VONA)</div>
                              <div className="metric-val">
                                {magmaFeed.vona ? magmaFeed.vona.volcano_name : "-"}
                              </div>
                              {magmaFeed.vona ? (
                                <div
                                  className="item-sub"
                                  style={{
                                    fontWeight: 600,
                                    color: vonaColor(magmaFeed.vona.color_code)
                                  }}
                                >
                                  {magmaFeed.vona.color_code}
                                </div>
                              ) : null}
                            </div>
                          </div>
                        ) : null}
                        {showFeedDetail ? (
                          <ul className="list-clean">
                            {magmaFeed.ground_movement ? (
                              <li className="list-row-item">
                                <div className="metric-label" style={{ fontWeight: 600 }}>Gerakan Tanah</div>
                                <div
                                  className="item-sub"
                                  style={{
                                    color: "var(--text-ice)",
                                    display: "-webkit-box",
                                    WebkitLineClamp: 2,
                                    WebkitBoxOrient: "vertical",
                                    overflow: "hidden"
                                  }}
                                >
                                  {formatFeedTitle(magmaFeed.ground_movement.title)}
                                </div>
                              </li>
                            ) : null}
                            {magmaFeed.earthquake ? (
                              <li className="list-row-item">
                                <div className="metric-label" style={{ fontWeight: 600 }}>Kajian Gempa</div>
                                <div
                                  className="item-sub"
                                  style={{
                                    color: "var(--text-ice)",
                                    display: "-webkit-box",
                                    WebkitLineClamp: 2,
                                    WebkitBoxOrient: "vertical",
                                    overflow: "hidden"
                                  }}
                                >
                                  {formatFeedTitle(magmaFeed.earthquake.title)}
                                </div>
                              </li>
                            ) : null}
                            {magmaFeed.press_releases.slice(0, 2).map((pr, idx) => (
                              <li key={idx} className="list-row-item">
                                <div className="metric-label" style={{ fontWeight: 600 }}>Siaran Pers</div>
                                <div
                                  className="item-sub"
                                  style={{
                                    color: "var(--text-ice)",
                                    display: "-webkit-box",
                                    WebkitLineClamp: 2,
                                    WebkitBoxOrient: "vertical",
                                    overflow: "hidden"
                                  }}
                                >
                                  {formatFeedTitle(pr.title)}
                                </div>
                              </li>
                            ))}
                          </ul>
                        ) : null}
                      </section>
                    ) : null}

                    <section className="section-block" aria-labelledby="dir-heading">
                      <div className="section-header">
                        <h2 id="dir-heading" className="section-title">
                          Gunung Api Indonesia ({filteredVolcanoes.length})
                        </h2>
                      </div>

                      <div className="form-group">
                        <input
                          type="text"
                          className="form-control"
                          placeholder="Cari nama gunung atau provinsi..."
                          value={searchQuery}
                          onChange={(e) => setSearchQuery(e.target.value)}
                        />
                      </div>

                      {loading ? (
                        <p className="summary-text">Memuat daftar gunung api...</p>
                      ) : (
                        <div style={{ maxHeight: 480, overflowY: "auto" }}>
                          {filteredVolcanoes.map((v) => (
                            <button
                              key={v.volcano_code}
                              type="button"
                              className="volcano-row-btn"
                              onClick={() => handleSelectVolcano(v.volcano_code)}
                            >
                              <div>
                                <div style={{ fontWeight: 600, color: "var(--text-ice)", fontSize: 13 }}>
                                  {v.volcano_name}
                                </div>
                                <div style={{ fontSize: 11.5, color: "var(--text-muted)" }}>
                                  {v.province}
                                </div>
                              </div>
                              <span className={`level-tag rank-${v.alert_rank}`}>
                                {v.alert_level.replace("Level ", "Lv.")}
                              </span>
                            </button>
                          ))}
                        </div>
                      )}
                    </section>
                  </>
                ) : null}
              </>
            ) : null}

            {activeTab !== "status" && !selectedCode ? (
              <section className="section-block">
                <div className="section-header">
                  <h2 className="section-title">Pilih Gunung Api</h2>
                </div>
                <div className="form-group">
                  <select
                    className="form-control"
                    value={selectedCode}
                    onChange={(e) => handleSelectVolcano(e.target.value)}
                  >
                    <option value="">-- Pilih gunung api --</option>
                    {(directory?.volcanoes ?? []).map((v) => (
                      <option key={v.volcano_code} value={v.volcano_code}>
                        {v.volcano_name} ({v.alert_level})
                      </option>
                    ))}
                  </select>
                </div>
              </section>
            ) : null}

            {activeTab === "route_shadow" && selectedCode ? (
              <section className="section-block" aria-labelledby="route-heading">
                <div className="section-header">
                  <h2 id="route-heading" className="section-title">
                    Rute Evakuasi: {selectedVolcanoItem?.volcano_name ?? selectedCode}
                  </h2>
                </div>

                <p className="summary-text" style={{ color: "var(--text-muted)" }}>
                  {shelterLoading
                    ? "Menyiapkan titik rekomendasi barak sekitar gunung..."
                    : shelterRec?.sites.length
                      ? `${shelterRec.sites.length} titik barak siap. Pilih titik awal di peta untuk membuat rute menuju barak terdekat.`
                      : "Pilih titik awal di peta untuk mencari jalur evakuasi."}
                </p>

                <div className="form-grid" style={{ marginBottom: 12 }}>
                  <button
                    type="button"
                    className="btn-primary"
                    onClick={() => setPickOriginMode((prev) => !prev)}
                    style={{
                      backgroundColor: pickOriginMode ? "#0f172a" : "var(--accent-teal)"
                    }}
                  >
                    {pickOriginMode ? "Klik Peta Sekarang..." : "Pilih Titik di Peta"}
                  </button>
                  <button
                    type="button"
                    className="drawer-toggle"
                    onClick={handlePickSlopeOrigin}
                    disabled={routeLoading}
                  >
                    Uji Titik Lereng
                  </button>
                </div>

                {pickedOrigin ? (
                  <div className="item-sub" style={{ marginBottom: 10 }}>
                    Titik awal: {pickedOrigin[1].toFixed(4)}, {pickedOrigin[0].toFixed(4)}
                  </div>
                ) : null}

                {locationAwareness && (locationAwareness.volcano_zone_name || locationAwareness.ground_movement_level) ? (
                  <div className="action-callout" style={{ marginBottom: 10 }}>
                    <strong>Kerawanan Titik Awal:</strong>{" "}
                    {locationAwareness.city ? `${locationAwareness.city}, ${locationAwareness.province}. ` : ""}
                    {locationAwareness.volcano_zone_name
                      ? `Zona KRB ${locationAwareness.volcano_zone_name}. `
                      : ""}
                    {locationAwareness.ground_movement_level
                      ? `Kerentanan Gerakan Tanah: ${locationAwareness.ground_movement_level}.`
                      : ""}
                  </div>
                ) : null}

                {routeLoading ? (
                  <p className="summary-text">Mencari rute jalan nyata...</p>
                ) : liveRoute ? (
                  <div className="result-area">
                    {liveRoute.feasible ? (
                      <>
                        <div className="metric-grid">
                          <div className="metric-cell">
                            <div className="metric-label">Jarak Rute</div>
                            <div className="metric-val">
                              {(liveRoute.distance_m / 1000).toFixed(1)} km
                            </div>
                          </div>
                          <div className="metric-cell">
                            <div className="metric-label">Estimasi Waktu</div>
                            <div className="metric-val">{liveRoute.duration_min} menit</div>
                          </div>
                        </div>
                        <div className="data-rows" style={{ marginBottom: 10 }}>
                          <div className="data-row">
                            <span className="data-label">Dari</span>
                            <span className="data-value">{liveRoute.origin_label}</span>
                          </div>
                          <div className="data-row">
                            <span className="data-label">Titik Aman</span>
                            <span className="data-value">{liveRoute.destination_label}</span>
                          </div>
                        </div>
                        {liveRoute.road_names.length > 0 ? (
                          <div style={{ marginBottom: 12 }}>
                            <div className="form-label" style={{ marginBottom: 4 }}>
                              Jalan yang Dilalui
                            </div>
                            <ol className="rec-list" style={{ marginBottom: 0 }}>
                              {liveRoute.road_names.map((road, idx) => (
                                <li key={idx}>{road}</li>
                              ))}
                            </ol>
                          </div>
                        ) : null}

                        <button
                          type="button"
                          className="drawer-toggle"
                          style={{
                            width: "100%",
                            marginBottom: shadowRoute ? 10 : 0,
                            borderColor: shadowRoute ? "var(--accent-red)" : undefined,
                            color: shadowRoute ? "var(--accent-red)" : undefined
                          }}
                          onClick={handleToggleShadowRoute}
                          disabled={shadowLoading}
                        >
                          {shadowLoading
                            ? "Mencari Jalur Alternatif..."
                            : shadowRoute
                              ? "Tutup Simulasi Jalur Putus"
                              : "Simulasi Jalur Utama Terputus"}
                        </button>

                        {shadowRoute ? (
                          shadowRoute.feasible ? (
                            <div className="metric-grid" style={{ marginBottom: 0 }}>
                              <div className="metric-cell" style={{ borderColor: "#fecaca", backgroundColor: "#fef2f2" }}>
                                <div className="metric-label" style={{ color: "var(--accent-red)" }}>
                                  Jalur Putus (Merah)
                                </div>
                                <div className="metric-val" style={{ fontSize: 12.5 }}>
                                  {(liveRoute.distance_m / 1000).toFixed(1)} km · {liveRoute.duration_min} mnt
                                </div>
                                <div className="item-sub">{liveRoute.destination_label}</div>
                              </div>
                              <div className="metric-cell" style={{ borderColor: "#99f6e4", backgroundColor: "#f0fdfa" }}>
                                <div className="metric-label" style={{ color: "var(--accent-teal)" }}>
                                  Jalur Alternatif (Hijau)
                                </div>
                                <div className="metric-val" style={{ fontSize: 12.5 }}>
                                  {(shadowRoute.distance_m / 1000).toFixed(1)} km · {shadowRoute.duration_min} mnt
                                </div>
                                <div className="item-sub">{shadowRoute.destination_label}</div>
                              </div>
                            </div>
                          ) : (
                            <div className="action-callout" style={{ backgroundColor: "#fef2f2", borderColor: "#fecaca", color: "#991b1b" }}>
                              <strong>Peringatan Keterisolasian:</strong> {shadowRoute.reason}
                            </div>
                          )
                        ) : null}
                      </>
                    ) : (
                      <div className="action-callout">{liveRoute.reason}</div>
                    )}
                  </div>
                ) : null}
              </section>
            ) : null}

            {activeTab === "shelter" && selectedCode ? (
              <section className="section-block" aria-labelledby="shelter-alloc-heading">
                <div className="section-header">
                  <h2 id="shelter-alloc-heading" className="section-title">
                    Rekomendasi Lokasi Barak: {selectedVolcanoItem?.volcano_name ?? selectedCode}
                  </h2>
                </div>

                <div className="form-group">
                  <label className="form-label" htmlFor="evacuees-input">
                    Estimasi Warga Terdampak (jiwa)
                  </label>
                  <input
                    id="evacuees-input"
                    type="number"
                    min={50}
                    max={100000}
                    step={50}
                    className="form-control"
                    value={estimatedEvacuees}
                    onChange={(e) => setEstimatedEvacuees(Math.max(50, Number(e.target.value) || 50))}
                  />
                </div>

                <button
                  type="button"
                  className="btn-primary"
                  onClick={handleRecommendShelters}
                  disabled={shelterLoading}
                >
                  {shelterLoading ? "Menganalisis Lokasi..." : "Cari Rekomendasi Lokasi Barak"}
                </button>

                {shelterRec ? (
                  <div className="result-area">
                    {shelterRec.sites.length === 0 ? (
                      <div className="action-callout">
                        Tidak ditemukan lokasi darat yang terhubung jalan di luar radius bahaya untuk gunung ini.
                      </div>
                    ) : (
                      <>
                        <ul className="list-clean">
                          {shelterRec.sites.map((site) => (
                            <li key={site.site_id} className="list-row-item">
                              <div className="item-head">
                                <span>{site.place_name}</span>
                                <span style={{ color: "var(--accent-teal)", whiteSpace: "nowrap" }}>
                                  ~{site.suggested_capacity} jiwa
                                </span>
                              </div>
                              <div className="item-sub" style={{ marginBottom: 6 }}>
                                {site.wind_safe ? "Aman dari arah angin" : "Searah angin (perlu mitigasi abu)"} ·{" "}
                                {site.distance_from_summit_km} km dari puncak
                              </div>
                              <ul className="factor-list" style={{ marginTop: 0 }}>
                                {site.reasons.map((r, i) => (
                                  <li key={i}>{r}</li>
                                ))}
                              </ul>
                            </li>
                          ))}
                        </ul>
                        <p className="provenance-note">{shelterRec.note}</p>
                      </>
                    )}
                  </div>
                ) : null}
              </section>
            ) : null}

            {activeTab === "risk" && selectedCode ? (
              <section className="section-block" aria-labelledby="risk-heading">
                <div className="section-header">
                  <h2 id="risk-heading" className="section-title">
                    Kerentanan Wilayah: {selectedVolcanoItem?.volcano_name ?? selectedCode}
                  </h2>
                </div>

                {riskSummary?.bpbd_contact ? (
                  <div className="metric-grid" style={{ marginBottom: 12 }}>
                    <div className="metric-cell">
                      <div className="metric-label">Kontak BPBD</div>
                      <div className="metric-val" style={{ fontSize: 12.5 }}>
                        {riskSummary.bpbd_contact.agency}
                      </div>
                      <div className="item-sub" style={{ fontWeight: 600, color: "var(--accent-teal)" }}>
                        {riskSummary.bpbd_contact.phone}
                      </div>
                    </div>
                    <div className="metric-cell">
                      <div className="metric-label">Darurat Nasional</div>
                      <div className="metric-val" style={{ fontSize: 12.5 }}>
                        BNPB / Basarnas
                      </div>
                      <div className="item-sub" style={{ fontWeight: 600, color: "var(--accent-orange)" }}>
                        {riskSummary.bpbd_contact.emergency_number}
                      </div>
                    </div>
                  </div>
                ) : null}

                {riskSummary ? (
                  <>
                    <ul className="list-clean">
                      {riskSummary.zones.map((zone) => {
                        const pct = Math.min(100, Math.round(zone.vulnerability_index * 100));
                        return (
                          <li key={zone.zone_id} className="list-row-item">
                            <div className="item-head">
                              <span>{zone.zone_name}</span>
                              <span style={{ color: "var(--accent-teal)" }}>
                                {zone.vulnerability_index.toFixed(2)} ({zone.priority_tier})
                              </span>
                            </div>
                            <div className="bar-track">
                              <div
                                className={`bar-fill ${zone.priority_tier === "Tinggi" ? "high" : ""}`}
                                style={{ width: `${pct}%` }}
                              />
                            </div>
                            {zone.missing_factors.length > 0 ? (
                              <div className="missing-note">
                                Data kurang: {zone.missing_factors.join(", ")}
                              </div>
                            ) : null}
                          </li>
                        );
                      })}
                    </ul>
                    <p className="provenance-note">{riskSummary.data_status}</p>
                  </>
                ) : (
                  <p className="summary-text">Memuat...</p>
                )}
              </section>
            ) : null}
          </div>
        </aside>
      ) : null}

      {photoModalOpen && magma?.photo_url ? (
        <div
          className="lightbox-backdrop"
          role="dialog"
          aria-modal="true"
          aria-label={`Foto pengamatan ${magma.volcano_name}`}
          onClick={() => setPhotoModalOpen(false)}
        >
          <div className="lightbox-dialog" onClick={(e) => e.stopPropagation()}>
            <div className="lightbox-header">
              <strong style={{ fontSize: 15 }}>
                Pengamatan Visual {magma.volcano_name} ({magma.alert_level})
              </strong>
              <button
                type="button"
                className="icon-btn"
                onClick={() => setPhotoModalOpen(false)}
                aria-label="Tutup foto"
              >
                <svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2.2" strokeLinecap="round" strokeLinejoin="round">
                  <path d="M18 6 6 18" />
                  <path d="m6 6 12 12" />
                </svg>
              </button>
            </div>
            <img
              src={magma.photo_url}
              alt={`Pengamatan visual ${magma.volcano_name}`}
              className="lightbox-img"
            />
          </div>
        </div>
      ) : null}
    </div>
  );
}

export default App;
