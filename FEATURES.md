# Daftar Fitur GEONERVA: PRD Awal dan Pengembangan

Dokumen ini merangkum seluruh fitur yang ada pada aplikasi GEONERVA saat ini, memisahkan fitur yang berasal dari [GEONERVA_PRD_v1.docx](file:///d:/coding/lomba%20api%20magma/GEONERVA_PRD_v1.docx) dan pengembangan tambahannya.

## 1. Fitur Berdasarkan PRD Awal

### FR-01 (P0): Integrasi dan Cache Status Resmi MAGMA (PVMBG)
* **Endpoint:** `GET /api/magma/latest`
* **Implementasi:** [magma_client.py](file:///d:/coding/lomba%20api%20magma/backend/app/services/magma_client.py), [config.py](file:///d:/coding/lomba%20api%20magma/backend/app/config.py)
* **Fungsi:** Mengambil dan menyimpan sementara (*cache* SQLite) status aktivitas gunung api tanpa mengubah teks resmi, menampilkan sumber `"MAGMA Indonesia, PVMBG"`, `published_at`, `fetched_at`, indikator `stale`, serta disclaimer bukan kanal peringatan resmi PVMBG. Kegagalan upstream tidak menimpa cache resmi; jika endpoint belum terkonfigurasi, backend memakai mode fallback berlabel simulasi eksplisit.

### FR-02 (P0): NervaRoute (Optimasi Rute Evakuasi)
* **Endpoint:** `POST /api/route`
* **Implementasi:** [nerva_route.py](file:///d:/coding/lomba%20api%20magma/backend/app/services/nerva_route.py)
* **Fungsi:** Menghitung rute evakuasi menggunakan algoritma A* berbobot dengan formula $C = \alpha T + \beta R + \gamma A + \delta K$ sesuai profil mobilitas (`umum`, `lansia_disabilitas`, `kendaraan_evakuasi`). Ruas terlarang dan zona rawan dihapus dari graf sebelum optimasi (*hard constraint*), bukan sekadar penalti biaya. Hasil dibandingkan terhadap baseline Dijkstra jarak terpendek pada graf yang sama, dan mengembalikan pesan eksplisit jika tidak ada rute layak.

### FR-03 (P0): NervaShadow (Simulasi Penutupan Ruas dan Keterisolasian)
* **Endpoint:** `POST /api/scenarios`, `GET /api/scenarios`, `GET /api/scenarios/{scenario_id}/isolation`
* **Implementasi:** [nerva_shadow.py](file:///d:/coding/lomba%20api%20magma/backend/app/services/nerva_shadow.py)
* **Fungsi:** Menyimpan skenario penutupan ruas jalan dan menghitung perubahan jumlah *connected components*, daftar simpul yang terisolasi dari seluruh pengungsian, serta penurunan jangkauan tiap posko pengungsian. Seluruh keluaran diberi label skenario simulasi.

### FR-04 (P0): NervaRisk (Indeks Kerentanan Deterministik)
* **Endpoint:** `GET /api/risk/summary`
* **Implementasi:** [nerva_risk.py](file:///d:/coding/lomba%20api%20magma/backend/app/services/nerva_risk.py), [merapi_vulnerability.json](file:///d:/coding/lomba%20api%20magma/backend/data/merapi_vulnerability.json)
* **Fungsi:** Menghitung Social Vulnerability Index deterministik ($V = \sum w_i x_i$, jumlah bobot = 1.0) per zona studi beserta kontribusi setiap faktor penyusun dan pelaporan eksplisit untuk indikator yang datanya hilang. Indeks ini dinyatakan bukan sebagai status bahaya resmi PVMBG dan bukan prediksi Machine Learning.

### FR-05 (P1): NervaTwin (Perbandingan Kondisi Sebelum dan Sesudah Skenario)
* **Implementasi:** Terintegrasi pada keluaran `NervaShadow` (`components_before` vs `components_after`, `reachable_nodes_before` vs `reachable_nodes_after`) dan panel `Rute & Skenario` di [App.tsx](file:///d:/coding/lomba%20api%20magma/frontend/src/App.tsx).

### FR-06 (P1): NervaShelter (Alokasi Kapasitas Pengungsian)
* **Endpoint:** `POST /api/shelters/allocate`
* **Implementasi:** [nerva_shelter.py](file:///d:/coding/lomba%20api%20magma/backend/app/services/nerva_shelter.py)
* **Fungsi:** Mengalokasikan pengungsi dari zona terdampak ke barak yang masih terhubung menggunakan *Minimum Cost Flow* (`networkx.min_cost_flow`) tanpa melebihi kapasitas terverifikasi/skenario, serta melaporkan secara eksplisit jumlah kebutuhan yang belum terpenuhi (*unmet demand*) akibat keterisolasian atau keterbatasan kapasitas.

---

## 2. Pengembangan Tambahan (Di Luar PRD Awal)

Pengembangan berikut ditambahkan setelah aturan kompetisi memperbolehkan pemanfaatan API pihak ketiga yang memenuhi lisensi dan atribusi:

### Integrasi Live Gempa Bumi Terbuka (BMKG TEWS)
* **Endpoint:** `GET /api/external/bmkg`
* **Implementasi:** [external_hazards.py](file:///d:/coding/lomba%20api%20magma/backend/app/services/external_hazards.py)
* **Fungsi:** Mengambil data JSON resmi terbuka BMKG (`autogempa.json` dan `gempadirasakan.json`) dengan cache backend, menghitung jarak episentrum ke Gunung Merapi, serta mencantumkan atribusi resmi BMKG. Fitur ini mewujudkan pemantauan multibencana geologi secara langsung.

### Integrasi Cuaca dan Arah Angin Real-Time Merapi (Open-Meteo)
* **Endpoint:** `GET /api/external/weather`
* **Implementasi:** [external_hazards.py](file:///d:/coding/lomba%20api%20magma/backend/app/services/external_hazards.py)
* **Fungsi:** Mengambil kecepatan angin, arah angin (derajat dan mata angin), curah hujan, serta suhu udara pada koordinat puncak Merapi sebagai konteks sekunder kewaspadaan sebaran abu vulkanik dan potensi lahar hujan, dengan catatan eksplisit bukan prakiraan resmi PVMBG.

### Pembaruan Antarmuka Operasional Tanpa Kotak Berlapis
* **Implementasi:** [index.css](file:///d:/coding/lomba%20api%20magma/frontend/src/index.css), [App.tsx](file:///d:/coding/lomba%20api%20magma/frontend/src/App.tsx), [MerapiMap.tsx](file:///d:/coding/lomba%20api%20magma/frontend/src/components/MerapiMap.tsx)
* **Fungsi:** Tata letak *map-first* dengan panel kiri berbasis garis pemisah tipis (*hairline dividers*), 4 tab terstruktur (`Status`, `Rute & Skenario`, `Alokasi Barak`, `Kerentanan`), visualisasi jalur `NervaRoute` dan ruas tertutup `NervaShadow` langsung di peta MapLibre GL JS, serta bebas dari elemen dekoratif AI-slop.

---

## 3. Roadmap Lanjutan (Belum Diimplementasikan)

* **FR-07 (P1) NervaOffline:** Service worker PWA penuh untuk akses peta dan data saat perangkat benar-benar luring.
* **FR-08 (P2) NervaInsight:** Model ML (XGBoost + SHAP) dan Graph Neural Network apabila dataset historis berlabel yang sah telah tersedia.
