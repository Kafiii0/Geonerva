import { useEffect, useState } from "react";
import type { VolcanoDirectoryResponse } from "../types";

interface LandingPageProps {
  directory: VolcanoDirectoryResponse | null;
  onEnterApp: () => void;
}

interface ReelScene {
  id: string;
  chapter: string;
  title: string;
  caption: string;
  image: string;
  motionClass: string;
}

const REEL_SCENES: ReelScene[] = [
  {
    id: "home",
    chapter: "01",
    title: "Pantauan 69 Gunung Api",
    caption: "Status aktivitas resmi, kejadian letusan VEN, peringatan penerbangan VONA, dan sebaran hotspot dalam satu peta.",
    image: "/preview/shot1_home.png",
    motionClass: "reel-motion-pan-right"
  },
  {
    id: "detail",
    chapter: "02",
    title: "Visual Kawah, Angin & Kegempaan",
    caption: "Foto kawah terkini, animasi arah angin real-time, grafik jumlah gempa vulkanik, dan arahan inti pos pengamatan.",
    image: "/preview/shot2_detail.png",
    motionClass: "reel-motion-zoom-in"
  },
  {
    id: "impact",
    chapter: "03",
    title: "Peta KRB Resmi & Zona Dampak",
    caption: "Lapisan KRB Gunungapi PVMBG seluruh Indonesia dipadukan dengan simulasi zona Kritis, Menengah, dan Waspada.",
    image: "/preview/shot3_impact.png",
    motionClass: "reel-motion-pan-left"
  },
  {
    id: "route",
    chapter: "04",
    title: "Rute Evakuasi & Jalur Alternatif",
    caption: "Cek kerawanan titik awal, temukan rute jalan raya tercepat menuju barak aman, dan uji skenario jalur terputus.",
    image: "/preview/shot4_route.png",
    motionClass: "reel-motion-zoom-out"
  }
];

const SCENE_DURATION_MS = 4800;

function GeonervaLogo({ size = 22, light = false }: { size?: number; light?: boolean }) {
  const iconW = Math.round(size * 0.94);
  const iconH = Math.round(size * 0.89);
  const offsetY = Math.max(1, Math.round(size * 0.07));
  return (
    <span
      className="geonerva-wordmark"
      aria-label="GEONERVA"
      style={{ fontSize: size, color: light ? "#f8fafc" : "#0b1220" }}
    >
      <span>GEONERV</span>
      <svg
        width={iconW}
        height={iconH}
        viewBox="0 0 26 22"
        fill="none"
        xmlns="http://www.w3.org/2000/svg"
        aria-hidden="true"
        style={{ marginLeft: -Math.round(size * 0.04), transform: `translateY(${offsetY}px)` }}
      >
        <path
          d="M1 21L10.8 4H15.2L25 21H19.8L16.8 15.5L13 12.6L9.2 15.5L6.2 21H1Z"
          fill={light ? "#14B8A6" : "#0F766E"}
        />
        <path
          d="M10.4 17.5L13 15.2L15.6 17.5L17.2 21H8.8L10.4 17.5Z"
          fill={light ? "#FFFFFF" : "#0F172A"}
          fillOpacity={light ? "0.22" : "0.18"}
        />
        <path
          d="M11.3 2.4C12.1 1.1 13.9 1.1 14.7 2.4L15.4 3.8H10.6L11.3 2.4Z"
          fill="#EA580C"
        />
      </svg>
    </span>
  );
}

export function LandingPage({ directory, onEnterApp }: LandingPageProps) {
  const [sceneIdx, setSceneIdx] = useState<number>(0);
  const [playing, setPlaying] = useState<boolean>(true);
  const [progress, setProgress] = useState<number>(0);

  useEffect(() => {
    if (!playing) return;
    const tickMs = 50;
    const step = (tickMs / SCENE_DURATION_MS) * 100;
    const timer = window.setInterval(() => {
      setProgress((prev) => {
        if (prev + step >= 100) {
          setSceneIdx((idx) => (idx + 1) % REEL_SCENES.length);
          return 0;
        }
        return prev + step;
      });
    }, tickMs);
    return () => window.clearInterval(timer);
  }, [playing]);

  const handleSelectScene = (idx: number) => {
    setSceneIdx(idx);
    setProgress(0);
  };

  const activeScene = REEL_SCENES[sceneIdx];
  const totalVolcanoes = directory?.total_count ?? 69;
  const siagaCount = directory?.counts_by_level["Level III"] ?? 3;
  const waspadaCount = directory?.counts_by_level["Level II"] ?? 24;

  return (
    <div className="lp-root">
      <header className="lp-nav">
        <div className="lp-wrap lp-nav-inner">
          <a href="#top" className="lp-brand-link">
            <GeonervaLogo size={19} />
          </a>
          <nav className="lp-nav-links" aria-label="Navigasi utama">
            <a href="#pratinjau">Pratinjau</a>
            <a href="#kemampuan">Kemampuan</a>
            <a href="#sumber">Sumber Data</a>
          </nav>
          <button type="button" className="lp-btn-pill-dark" onClick={onEnterApp}>
            Buka Peta
          </button>
        </div>
      </header>

      <main id="top">
        <section className="lp-hero">
          <div className="lp-wrap lp-hero-inner">
            <div className="lp-hero-logo lp-fade-1">
              <GeonervaLogo size={76} />
            </div>

            <h1 className="lp-hero-title lp-fade-2">
              Kenali gunung api.<br />
              <span>Siapkan jalur aman lebih cepat.</span>
            </h1>

            <p className="lp-hero-sub lp-fade-3">
              Platform web terbuka yang memadukan laporan resmi MAGMA Indonesia (PVMBG),
              peta KRB seluruh Indonesia, cuaca real-time, dan rute evakuasi jalan raya nyata.
            </p>

            <div className="lp-hero-actions lp-fade-4">
              <button type="button" className="lp-btn-primary" onClick={onEnterApp}>
                Buka Peta Interaktif
              </button>
              <a href="#pratinjau" className="lp-btn-secondary">
                Tonton Pratinjau
              </a>
            </div>

            <div className="lp-live-bar lp-fade-4" aria-label="Status live gunung api Indonesia">
              <span className="lp-live-item">
                <strong>{totalVolcanoes}</strong> Gunung Terpantau
              </span>
              <span className="lp-live-sep" />
              <span className="lp-live-item">
                <span className="status-dot" style={{ backgroundColor: "#ea580c" }} />
                Siaga <strong>{siagaCount}</strong>
              </span>
              <span className="lp-live-sep" />
              <span className="lp-live-item">
                <span className="status-dot" style={{ backgroundColor: "#d97706" }} />
                Waspada <strong>{waspadaCount}</strong>
              </span>
              <span className="lp-live-sep" />
              <span className="lp-live-item">
                MAGMA Indonesia, PVMBG
              </span>
            </div>
          </div>
        </section>

        <section id="pratinjau" className="lp-stage-dark">
          <div className="lp-wrap">
            <div className="lp-stage-header">
              <h2 className="lp-stage-title">Satu peta. Seluruh Indonesia.</h2>
              <p className="lp-stage-sub">
                Dari pemantauan kawah hingga rute evakuasi jalan raya dalam satu antarmuka yang bersih.
              </p>
            </div>

            <div className="lp-cinema-glow">
              <div className="reel-frame lp-cinema-frame" aria-label="Pratinjau interaktif GEONERVA">
                <div className="reel-viewport">
                  {REEL_SCENES.map((scene, idx) => (
                    <img
                      key={scene.id}
                      src={scene.image}
                      alt={scene.title}
                      className={`reel-img ${scene.motionClass} ${idx === sceneIdx ? "active" : ""}`}
                      style={{ animationPlayState: playing ? "running" : "paused" }}
                    />
                  ))}
                  <div className="reel-scrim" />

                  <div className="reel-topbar">
                    <span className="reel-live-badge">
                      <span className="reel-live-dot" />
                      GEONERVA LIVE PREVIEW
                    </span>
                    <button
                      type="button"
                      className="reel-play-btn"
                      onClick={() => setPlaying((p) => !p)}
                      aria-label={playing ? "Jeda pratinjau" : "Putar pratinjau"}
                    >
                      {playing ? (
                        <>
                          <svg width="12" height="12" viewBox="0 0 24 24" fill="currentColor" aria-hidden="true">
                            <rect x="6" y="4" width="4" height="16" rx="1" />
                            <rect x="14" y="4" width="4" height="16" rx="1" />
                          </svg>
                          Jeda
                        </>
                      ) : (
                        <>
                          <svg width="12" height="12" viewBox="0 0 24 24" fill="currentColor" aria-hidden="true">
                            <polygon points="6,4 20,12 6,20" />
                          </svg>
                          Putar
                        </>
                      )}
                    </button>
                  </div>

                  <div className="reel-overlay-bottom">
                    <div className="reel-caption-wrap">
                      <div className="reel-chapter">
                        {activeScene.chapter} / 0{REEL_SCENES.length}
                      </div>
                      <h3 className="reel-title">{activeScene.title}</h3>
                      <p className="reel-desc">{activeScene.caption}</p>
                    </div>
                    <button type="button" className="reel-enter-btn" onClick={onEnterApp}>
                      Coba Langsung
                    </button>
                  </div>
                </div>

                <div className="reel-controls" role="tablist" aria-label="Bab pratinjau">
                  {REEL_SCENES.map((scene, idx) => {
                    const fillPct = idx < sceneIdx ? 100 : idx === sceneIdx ? progress : 0;
                    return (
                      <button
                        key={scene.id}
                        type="button"
                        role="tab"
                        aria-selected={idx === sceneIdx}
                        className={`reel-tab-btn ${idx === sceneIdx ? "active" : ""}`}
                        onClick={() => handleSelectScene(idx)}
                      >
                        <span className="reel-progress-track">
                          <span
                            className="reel-progress-fill"
                            style={{ width: `${fillPct}%` }}
                          />
                        </span>
                        <span className="reel-tab-label">
                          {scene.chapter}. {scene.title}
                        </span>
                      </button>
                    );
                  })}
                </div>
              </div>
            </div>
          </div>
        </section>

        <section id="kemampuan" className="lp-bento-section">
          <div className="lp-wrap">
            <div className="lp-section-head">
              <h2 className="lp-h2-display">Dirancang untuk kejelasan saat genting.</h2>
              <p className="lp-h2-sub">
                Setiap lapisan informasi disusun agar warga, relawan, dan petugas daerah dapat bertindak tanpa kebingungan.
              </p>
            </div>

            <div className="lp-bento-grid">
              <article className="lp-bento-card lp-span-7">
                <div className="lp-bento-eyebrow">Data Resmi PVMBG</div>
                <h3>69 Gunung Api &amp; 4 Layer KRB Indonesia</h3>
                <p>
                  Laporan aktivitas harian, foto visual kawah, grafik kegempaan vulkanik, letusan VEN, peringatan penerbangan VONA, hingga lapisan WMS resmi KRB Gunungapi, Zona Rekomendasi, Gerakan Tanah, dan Gempa Bumi.
                </p>
                <div className="lp-bento-metrics">
                  <div>
                    <strong>{totalVolcanoes}</strong>
                    <span>Gunung Api</span>
                  </div>
                  <div>
                    <strong>4 Layer</strong>
                    <span>WMS PVMBG</span>
                  </div>
                  <div>
                    <strong>Live</strong>
                    <span>VEN &amp; VONA</span>
                  </div>
                </div>
              </article>

              <article className="lp-bento-card lp-bento-dark lp-span-5">
                <div className="lp-bento-eyebrow">Konteks Lingkungan</div>
                <h3>Animasi Arah Angin, Gempa &amp; Hotspot</h3>
                <p>
                  Partikel arah angin bergerak langsung di peta mengikuti data Open-Meteo, dipadukan dengan gempa terkini BMKG dan deteksi titik panas NASA FIRMS dalam radius 25 km.
                </p>
              </article>

              <article className="lp-bento-card lp-span-5">
                <div className="lp-bento-eyebrow">Kesiapsiagaan</div>
                <h3>Simulasi Zona Dampak</h3>
                <p>
                  Memetakan jangkauan zona Kritis, Menengah, dan Waspada beserta potensi ancaman dan rekomendasi keselamatan bagi warga di sekitar lereng.
                </p>
                <div className="lp-zone-pills">
                  <span className="lp-zone-pill high">Zona Kritis</span>
                  <span className="lp-zone-pill mid">Zona Menengah</span>
                  <span className="lp-zone-pill low">Zona Waspada</span>
                </div>
              </article>

              <article className="lp-bento-card lp-span-7">
                <div className="lp-bento-eyebrow">Evakuasi &amp; Barak</div>
                <h3>Rute Jalan Raya Nyata &amp; Simulasi Jalur Putus</h3>
                <p>
                  Pilih titik warga di peta untuk memeriksa kerawanan KRB, menghitung rute kendaraan tercepat menuju barak aman, menguji rute alternatif apabila jalur utama terputus, serta melihat kontak darurat BPBD setempat.
                </p>
              </article>
            </div>
          </div>
        </section>

        <section id="sumber" className="lp-sources-section">
          <div className="lp-wrap">
            <h2 className="lp-sources-title">Sumber Data Terbuka &amp; Resmi</h2>
            <div className="lp-sources-row">
              <span>MAGMA Indonesia (PVMBG)</span>
              <span>BMKG TEWS</span>
              <span>Open-Meteo</span>
              <span>NASA FIRMS</span>
              <span>OpenStreetMap / OSRM</span>
            </div>
          </div>
        </section>
      </main>

      <footer className="lp-footer">
        <div className="lp-wrap lp-footer-inner">
          <div className="lp-footer-left">
            <GeonervaLogo size={20} />
            <p className="lp-footer-note">
              Status resmi aktivitas gunung api bersumber dari MAGMA Indonesia, PVMBG (Kementerian ESDM). Aplikasi ini bukan kanal peringatan resmi PVMBG; seluruh simulasi zona, rekomendasi barak, dan rute merupakan alat bantu kesiapsiagaan.
            </p>
          </div>
          <button type="button" className="lp-btn-primary" onClick={onEnterApp}>
            Mulai Pantau Sekarang
          </button>
        </div>
      </footer>
    </div>
  );
}
