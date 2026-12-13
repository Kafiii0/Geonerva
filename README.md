# GEONERVA

**Beyond Early Warning. Toward Intelligent Resilience.**

Sistem pendukung keputusan mitigasi dan evakuasi bencana geologi berbasis data MAGMA Indonesia (PVMBG). Dibuat untuk MAGMA API Hackathon 2026.

**Demo:** https://geonerva.vercel.app/

> Sumber data: MAGMA Indonesia, PVMBG. Aplikasi ini bukan kanal peringatan resmi PVMBG. Ikuti arahan petugas berwenang.

## Permasalahan

Status aktivitas gunung api belum menjawab wilayah mana yang kehilangan akses bila jalan tertutup, ke mana warga bisa mengungsi, dan siapa yang perlu didampingi.

## Fitur Utama

| Fitur | Cara kerja |
|---|---|
| Peta gunung api | Status, laporan, dan rekomendasi dari MAGMA |
| NervaRoute | Rute evakuasi sesuai profil mobilitas (algoritma A*) |
| NervaShadow | Simulasi penutupan jalan dan deteksi wilayah terisolasi |
| NervaShelter | Alokasi pengungsi dan rekomendasi lokasi barak |
| NervaRisk | Indeks kerentanan wilayah |
| Informasi tambahan | Gempa (BMKG), cuaca dan angin, titik panas |

## Cara Penggunaan

1. Pilih gunung api, lalu baca status resmi dan waktu datanya.
2. Buka **Rute Evakuasi** dan pilih titik awal di peta.
3. Simulasikan jalur utama terputus untuk melihat alternatif.
4. Buka **Barak** dan **Kerentanan** sebagai bahan pertimbangan.
5. Verifikasi rencana bersama BPBD atau perangkat desa.

## Teknologi

- **Backend:** Python, FastAPI, NetworkX, SQLite
- **Frontend:** React, TypeScript, Vite, MapLibre GL JS

## Instalasi

Kebutuhan: Python 3.12 dan Node.js 20 atau lebih baru.

### Backend

```bash
cd backend
python -m venv .venv
source .venv/bin/activate      # Windows: .venv\Scripts\activate
pip install -r requirements.txt
cp .env.example .env           # Windows: copy .env.example .env
uvicorn app.main:app --port 8000
```

Isi file `.env` sebelum menjalankan server:

```env
MAGMA_API_BASE_URL=https://vsi.esdm.go.id/data
MAGMA_USERNAME=app_id_anda
MAGMA_PASSWORD=secret_key_anda
```

Jangan pernah meng-commit file `.env`.

### Frontend

```bash
cd frontend
npm ci
npm run dev
```

Buka http://localhost:5173

## Pemanfaatan API MAGMA

Semua permintaan dilakukan dari backend, lalu disimpan di cache.

| Endpoint | Kegunaan |
|---|---|
| `POST /api/login/stakeholder` | Autentikasi |
| `GET /api/v2/volcano/list` | Daftar gunung api |
| `GET /api/v2/volcano/var/{kode}` | Laporan aktivitas |
| `GET /api/v2/volcano/ven/latest` | Informasi letusan |
| `GET /api/v2/volcano/vona/latest` | VONA |
| `GET /api/v2/ground-movement/latest` | Gerakan tanah |
| `GET /api/v2/earthquake-tsunami/latest` | Gempa dan tsunami |
| `GET /api/v2/press-release` | Siaran pers |
| `GET /api/public/geohazard/my-location` | Cek lokasi |
| `GET /api/public/geohazard/map-layer/wms` | Layer zonasi |

## Pengujian dan Keamanan

```bash
cd backend && python -m pytest && pip install pip-audit && pip-audit -r requirements.txt
cd frontend && npm run build && npm audit
```

Hasil per 12 Desember 2026: 11 tes lulus, build berhasil, serta `pip-audit` dan `npm audit` tanpa temuan.

## Komponen dan Lisensi

| Komponen | Versi | Lisensi | Sumber |
|---|---|---|---|
| FastAPI | 0.168.0 | MIT | PyPI |
| Starlette | 1.10.0 | BSD-3-Clause | PyPI |
| Uvicorn | 0.32.1 | BSD-3-Clause | PyPI |
| Pydantic | 2.10.3 | MIT | PyPI |
| pydantic-settings | 2.6.1 | MIT | PyPI |
| HTTPX | 0.28.1 | BSD-3-Clause | PyPI |
| NetworkX | 3.4.2 | BSD-3-Clause | PyPI |
| pytest | 9.2.0 | MIT | PyPI |
| pytest-asyncio | 1.5.0 | Apache-2.0 | PyPI |
| React, React DOM | 19.3.1 | MIT | npm |
| MapLibre GL JS | 5.24.1 | BSD-3-Clause | npm |
| Vite | 6.4.6 | MIT | npm |
| @vitejs/plugin-react | 4.7.0 | MIT | npm |
| TypeScript | 5.9.3 | Apache-2.0 | npm |

**Layanan dan data eksternal:** OpenStreetMap (ODbL), OSRM, Nominatim, BMKG, Open-Meteo, NASA FIRMS (opsional), dan Esri World Imagery (proprietary, dengan OpenStreetMap sebagai alternatif).

## Batasan

- Graf jalan studi, titik pengungsian, dan indikator kerentanan Merapi masih data simulasi.
- Rekomendasi rute dan barak perlu diverifikasi di lapangan.

## Penggunaan Asisten AI

- **Claude (Anthropic):** penyusunan proposal dan README, audit dependensi, perbaikan atribusi, pembatasan login, dan pembaruan versi.
- **Lainnya:** _(isi oleh tim)_

## Tim

**Nama tim:** _(isi)_
**Perguruan tinggi:** _(isi)_
**Anggota:** _(isi)_
