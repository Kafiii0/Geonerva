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
    title: "Pantauan 69 Gunung Api Indonesia",
    caption: "Status aktivitas resmi, kejadian letusan VEN, peringatan penerbangan VONA, dan sebaran titik panas dalam satu peta.",
    image: "/preview/shot1_home.png",
    motionClass: "reel-motion-pan-right"
  },
  {
    id: "detail",
    chapter: "02",
    title: "Laporan Visual, Cuaca & Kegempaan",
    caption: "Foto kawah terbaru, arah angin real-time, grafik jumlah gempa vulkanik, dan arahan inti dari pos pengamatan.",
    image: "/preview/shot2_detail.png",
    motionClass: "reel-motion-zoom-in"
  },
  {
    id: "impact",
    chapter: "03",
    title: "Peta KRB Resmi & Simulasi Zona Dampak",
    caption: "Lapisan KRB Gunungapi PVMBG seluruh Indonesia dipadukan dengan simulasi zona Kritis, Menengah, dan Waspada.",
    image: "/preview/shot3_impact.png",
    motionClass: "reel-motion-pan-left"
  },
  {
    id: "route",
    chapter: "04",
    title: "Rute Evakuasi Jalan Raya & Jalur Alternatif",
    caption: "Cek kerawanan titik awal, temukan rute tercepat menuju barak aman, dan uji skenario jika jalur utama terputus.",
    image: "/preview/shot4_route.png",
    motionClass: "reel-motion-zoom-out"
  }
];

const SCENE_DURATION_MS = 4800;

function GeonervaLogo({ size = 22 }: { size?: number }) {
  const iconW = Math.round(size * 0.94);
  const iconH = Math.round(size * 0.89);
  const offsetY = Math.max(1, Math.round(size * 0.07));
  return (
    <span
      className="geonerva-wordmark"
      aria-label="GEONERVA"
      style={{ fontSize: size }}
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
    <div className="landing-page">
      <header className="landing-nav">
        <div className="landing-container landing-nav-inner">
          <a href="#top" className="landing-brand">
            <GeonervaLogo size={20} />
          </a>

          <nav className="landing-links" aria-label="Navigasi utama">
            <a href="#tentang">Tentang</a>
            <a href="#pratinjau">Pratinjau</a>
            <a href="#fitur">Kemampuan</a>
          </nav>

          <button type="button" className="landing-cta-sm" onClick={onEnterApp}>
            Buka Peta
          </button>
        </div>
      </header>

      <main id="top">
        <section id="tentang" className="landing-hero-center">
          <div className="landing-container">
            <div className="landing-brand-hero">
              <div className="landing-logo-stage">
                <GeonervaLogo size={64} />
              </div>

              <h1 className="landing-h1-center">
                Peta Kesiapsiagaan Gunung Api &amp; Evakuasi Indonesia
              </h1>

              <p className="landing-lead-center">
                GEONERVA adalah platform web terbuka untuk memantau aktivitas 69 gunung api
                Indonesia dari data resmi MAGMA Indonesia (PVMBG), lalu menerjemahkannya menjadi
                informasi praktis: peta KRB resmi, arah angin, lokasi barak aman, hingga rute
                evakuasi jalan raya.
              </p>

              <div className="landing-hero-actions-center">
                <button type="button" className="landing-cta-primary" onClick={onEnterApp}>
                  Buka Peta Interaktif
                </button>
                <a href="#pratinjau" className="landing-cta-ghost">
                  Tonton Pratinjau
                </a>
              </div>

              <div className="landing-pill-strip" aria-label="Ringkasan status gunung api">
                <span className="landing-pill">
                  <strong>{totalVolcanoes}</strong> Gunung Terpantau
                </span>
                <span className="landing-pill">
                  <span className="status-dot" style={{ backgroundColor: "var(--accent-orange)" }} />
                  Siaga <strong>{siagaCount}</strong>
                </span>
                <span className="landing-pill">
                  <span className="status-dot" style={{ backgroundColor: "var(--accent-gold)" }} />
                  Waspada <strong>{waspadaCount}</strong>
                </span>
                <span className="landing-pill">
                  Sumber: <strong>MAGMA Indonesia, PVMBG</strong>
                </span>
              </div>
            </div>

            <div id="pratinjau" className="reel-frame" aria-label="Pratinjau video interaktif GEONERVA">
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
                    PRATINJAU APLIKASI
                  </span>
                  <button
                    type="button"
                    className="reel-play-btn"
                    onClick={() => setPlaying((p) => !p)}
                    aria-label={playing ? "Jeda pratinjau" : "Putar pratinjau"}
                  >
                    {playing ? (
                      <>
                        <svg width="13" height="13" viewBox="0 0 24 24" fill="currentColor" aria-hidden="true">
                          <rect x="6" y="4" width="4" height="16" rx="1" />
                          <rect x="14" y="4" width="4" height="16" rx="1" />
                        </svg>
                        Jeda
                      </>
                    ) : (
                      <>
                        <svg width="13" height="13" viewBox="0 0 24 24" fill="currentColor" aria-hidden="true">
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
                    <h2 className="reel-title">{activeScene.title}</h2>
                    <p className="reel-desc">{activeScene.caption}</p>
                  </div>
                  <button type="button" className="reel-enter-btn" onClick={onEnterApp}>
                    Masuk ke Peta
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
        </section>

        <section id="fitur" className="landing-section">
          <div className="landing-container">
            <h2 className="landing-h2">Apa yang Ada di GEONERVA</h2>
            <p className="landing-section-sub">
              Dibangun dengan komponen open-source dan menampilkan data resmi MAGMA Indonesia apa adanya tanpa mengubah status peringatan PVMBG.
            </p>
            <div className="landing-feature-grid">
              <article className="landing-card">
                <div className="landing-card-num">01</div>
                <h3>Status Resmi &amp; Peta KRB PVMBG</h3>
                <p>
                  Menampilkan laporan aktivitas 69 gunung api, foto kawah, grafik kegempaan, letusan VEN, VONA, serta lapisan WMS resmi KRB Gunungapi, Zona Rekomendasi, Gerakan Tanah, dan Gempa Bumi seluruh Indonesia.
                </p>
              </article>
              <article className="landing-card">
                <div className="landing-card-num">02</div>
                <h3>Konteks Cuaca, Gempa &amp; Hotspot</h3>
                <p>
                  Memadukan data pendamping arah angin dan curah hujan (Open-Meteo), gempa terkini (BMKG), serta titik panas permukaan (NASA FIRMS) di sekitar gunung yang dipantau.
                </p>
              </article>
              <article className="landing-card">
                <div className="landing-card-num">03</div>
                <h3>Rute Evakuasi &amp; Simulasi Jalur Putus</h3>
                <p>
                  Menghitung jalur kendaraan di jalan raya nyata menuju barak aman di luar radius bahaya, memeriksa kerawanan titik awal, dan menguji rute alternatif jika jalur utama terputus.
                </p>
              </article>
              <article className="landing-card">
                <div className="landing-card-num">04</div>
                <h3>Rekomendasi Barak &amp; Kontak BPBD</h3>
                <p>
                  Membantu memetakan titik barak yang terhubung jalan raya, memperlihatkan prioritas kerentanan wilayah, serta menyediakan nomor darurat BPBD setempat dan layanan nasional.
                </p>
              </article>
            </div>
          </div>
        </section>
      </main>

      <footer className="landing-footer">
        <div className="landing-container landing-footer-inner">
          <div>
            <div className="landing-footer-brand">
              <GeonervaLogo size={18} />
            </div>
            <p className="landing-footer-note">
              Sumber data kebencanaan geologi: MAGMA Indonesia, PVMBG (Kementerian ESDM). Aplikasi ini bukan kanal peringatan resmi PVMBG; fitur simulasi dampak dan rekomendasi jalur berfungsi sebagai alat bantu kesiapsiagaan.
            </p>
          </div>
          <button type="button" className="landing-cta-primary" onClick={onEnterApp}>
            Buka Peta Sekarang
          </button>
        </div>
      </footer>
    </div>
  );
}
