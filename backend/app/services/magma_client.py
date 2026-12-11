from __future__ import annotations

import asyncio
import html
import json
import re
from datetime import datetime, timezone
from html import unescape
from typing import Any

import httpx

from app.config import Settings
from app.models.magma import (
    OFFICIAL_DISCLAIMER,
    MagmaStatusResponse,
    VolcanoDirectoryItem,
    VolcanoDirectoryResponse,
)
from app.storage.database import Database

MAGMA_ACTIVITY_URL = "https://magma.esdm.go.id/v1/gunung-api/tingkat-aktivitas"

LEVEL_RANK_MAP = {
    "Level IV": 4,
    "Level III": 3,
    "Level II": 2,
    "Level I": 1,
}

STATUS_LABEL_MAP = {
    4: "Level IV (Awas)",
    3: "Level III (Siaga)",
    2: "Level II (Waspada)",
    1: "Level I (Normal)",
}


def _extract_coords(html: str) -> tuple[float, float] | None:
    m = re.search(
        r"(-?\d+(?:\.\d{1,6})?),\s*(9\d(?:\.\d{1,6})?|1[0-4]\d(?:\.\d{1,6})?)",
        html,
    )
    if m:
        return float(m.group(1)), float(m.group(2))
    m2 = re.search(
        r"Latitude\s*(-?\d+(?:\.\d+)?)\s*&deg;[^<]*?Longitude\s*(\d+(?:\.\d+)?)\s*&deg;",
        html,
        flags=re.I | re.S,
    )
    if m2:
        return float(m2.group(1)), float(m2.group(2))
    return None


def _extract_radius_km(recommendations: list[str]) -> float | None:
    for rec in recommendations:
        rad_match = re.search(r"(\d+(?:[.,]\d+)?)\s*(?:km|kilometer)\b", rec, flags=re.I)
        if rad_match:
            return float(rad_match.group(1).replace(",", "."))
        meter_match = re.search(r"radius\s+(\d+(?:[.,]\d+)?)\s*meter\b", rec, flags=re.I)
        if meter_match:
            return round(float(meter_match.group(1).replace(",", ".")) / 1000.0, 2)
    return None


def _slug_code(name: str) -> str:
    cleaned = re.sub(r"[^A-Za-z0-9]+", "_", name.strip().upper()).strip("_")
    return cleaned or "UNKNOWN"


def _alert_rank(alert_level: str) -> int:
    for prefix, rank in LEVEL_RANK_MAP.items():
        if prefix in alert_level:
            return rank
    return 1


def _strip_html_lines(html: str) -> list[str]:
    text = re.sub(r"<script.*?</script>", " ", html, flags=re.S)
    text = re.sub(r"<style.*?</style>", " ", text, flags=re.S)
    text = re.sub(r"<[^>]+>", "\n", text)
    lines = [re.sub(r"\s+", " ", unescape(line)).strip() for line in text.splitlines()]
    return [line for line in lines if line]


def parse_magma_directory_html(html: str, fetched_at: datetime) -> list[VolcanoDirectoryItem]:
    start_idx = html.find("Level IV (Awas)")
    second_idx = html.find("Level IV (Awas)", start_idx + 1) if start_idx != -1 else -1
    body = html[second_idx:] if second_idx != -1 else html

    level_pattern = re.compile(r"(Level (?:IV|III|II|I)\s*\([^)]+\))")
    row_pattern = re.compile(
        r"<td>\s*([^<]+?)\s*<a\s+href=\"(https://magma\.esdm\.go\.id/v1/gunung-api/laporan/[^\"]+)\"",
        re.S,
    )

    parts = level_pattern.split(body)
    items: list[VolcanoDirectoryItem] = []
    seen_codes: set[str] = set()
    current_level = "Level I (Normal)"

    for part in parts:
        if level_pattern.fullmatch(part):
            current_level = part.strip()
            continue
        for match in row_pattern.finditer(part):
            raw_title = re.sub(r"\s+", " ", unescape(match.group(1))).strip()
            report_url = match.group(2).strip()
            if " - " in raw_title:
                name_part, province_part = raw_title.split(" - ", 1)
            else:
                name_part, province_part = raw_title, ""
            volcano_name = name_part.strip()
            volcano_code = _slug_code(volcano_name)
            if volcano_code in seen_codes:
                continue
            seen_codes.add(volcano_code)
            items.append(
                VolcanoDirectoryItem(
                    volcano_code=volcano_code,
                    volcano_name=volcano_name,
                    province=province_part.strip(),
                    alert_level=current_level,
                    alert_rank=_alert_rank(current_level),
                    report_url=report_url,
                    fetched_at=fetched_at,
                )
            )
    return items


def parse_magma_report_html(
    html: str,
    item: VolcanoDirectoryItem,
    fetched_at: datetime,
) -> MagmaStatusResponse:
    coords = _extract_coords(html)
    lat = coords[0] if coords else item.latitude
    lon = coords[1] if coords else item.longitude

    lines = _strip_html_lines(html)
    report_period = ""
    visual_lines: list[str] = []
    seismic_items: list[str] = []
    recommendations: list[str] = []

    stop_headers = {
        "VONA",
        "Data Dasar",
        "Tentang MAGMA",
        "Bagikan",
        "Keterangan Lainnya",
        "Klimatologi",
        "Pengamatan Kegempaan",
        "Rekomendasi",
    }
    footer_markers = (
        "copyright",
        "all rights reserved",
        "pusat vulkanologi",
        "kementerian esdm",
        "badan geologi",
    )
    bullet_prefix = re.compile(r"^(?:\(\d+\)|\d+[.)]+|[A-Z]\.)\s*")

    for idx, line in enumerate(lines):
        if not report_period and "periode" in line.lower() and item.volcano_name.lower() in line.lower():
            report_period = line
        elif line == "Pengamatan Visual":
            for next_line in lines[idx + 1 : idx + 5]:
                if next_line in stop_headers:
                    break
                visual_lines.append(next_line)
        elif line == "Pengamatan Kegempaan":
            for next_line in lines[idx + 1 : idx + 10]:
                if next_line in stop_headers or next_line.lower() == "rekomendasi":
                    break
                if len(next_line) >= 6 and not next_line.lower().startswith("nihil"):
                    seismic_items.append(next_line)
        elif line.lower() == "rekomendasi":
            for next_line in lines[idx + 1 : idx + 12]:
                low = next_line.lower()
                if (
                    next_line in stop_headers
                    or next_line.startswith("Lihat")
                    or any(fm in low for fm in footer_markers)
                ):
                    break
                if low == "rekomendasi":
                    continue
                cleaned = bullet_prefix.sub("", next_line).strip()
                if len(cleaned) >= 15:
                    recommendations.append(cleaned)
            break

    summary = " ".join(visual_lines).strip() or f"Status {item.alert_level} di {item.province}."
    radius_km = _extract_radius_km(recommendations)

    photo_url: str | None = None
    for img_m in re.finditer(r'<img[^>]+src="([^"]+)"', html, flags=re.I):
        src = img_m.group(1).strip()
        low = src.lower()
        filename = low.rsplit("/", 1)[-1]
        if any(skip in filename for skip in ("logo", "avatar", "icon", "badge", "spinner")):
            continue
        if "/storage/var/" in low or "/img/ga/" in low or low.endswith((".jpg", ".jpeg", ".png")):
            photo_url = src
            break

    return MagmaStatusResponse(
        source="MAGMA Indonesia, PVMBG",
        volcano_code=item.volcano_code,
        volcano_name=item.volcano_name,
        province=item.province,
        alert_level=item.alert_level,
        alert_rank=item.alert_rank,
        latitude=lat,
        longitude=lon,
        summary=summary,
        seismic_items=seismic_items[:4],
        recommendations=recommendations,
        hazard_radius_km=radius_km,
        report_period=report_period,
        report_url=item.report_url,
        photo_url=photo_url,
        published_at=None,
        fetched_at=fetched_at,
        stale=False,
        is_simulation_fallback=False,
        disclaimer=OFFICIAL_DISCLAIMER,
    )


class MagmaService:
    """Adapter MAGMA (API resmi atau portal publik MAGMA PVMBG) dengan cache persisten."""

    def __init__(
        self,
        settings: Settings,
        db: Database,
        http_client: httpx.AsyncClient | None = None,
    ) -> None:
        self.settings = settings
        self.db = db
        self._http_client = http_client
        self._lock = asyncio.Lock()
        self._dir_lock = asyncio.Lock()
        self._last_upstream_attempt: datetime | None = None

    def _now(self) -> datetime:
        return datetime.now(timezone.utc)

    def _load_cached(self, volcano_code: str) -> tuple[MagmaStatusResponse, bool] | None:
        with self.db.connect() as conn:
            row = conn.execute(
                "SELECT payload_json, is_official FROM magma_cache WHERE volcano_code = ?",
                (volcano_code.upper(),),
            ).fetchone()
        if row is None:
            return None
        payload = json.loads(row["payload_json"])
        return MagmaStatusResponse.model_validate(payload), bool(row["is_official"])

    def _save_cached(self, status: MagmaStatusResponse, is_official: bool) -> None:
        with self.db.connect() as conn:
            conn.execute(
                """
                INSERT INTO magma_cache (volcano_code, payload_json, fetched_at, is_official)
                VALUES (?, ?, ?, ?)
                ON CONFLICT(volcano_code) DO UPDATE SET
                    payload_json = excluded.payload_json,
                    fetched_at = excluded.fetched_at,
                    is_official = excluded.is_official
                """,
                (
                    status.volcano_code.upper(),
                    status.model_dump_json(),
                    status.fetched_at.isoformat(),
                    1 if is_official else 0,
                ),
            )

    def _load_directory_cache(self) -> list[VolcanoDirectoryItem]:
        with self.db.connect() as conn:
            rows = conn.execute("SELECT payload_json FROM volcano_directory").fetchall()
        items = [VolcanoDirectoryItem.model_validate(json.loads(r["payload_json"])) for r in rows]
        items.sort(key=lambda x: (-x.alert_rank, x.volcano_name))
        return items

    def _save_directory_cache(self, items: list[VolcanoDirectoryItem]) -> None:
        with self.db.connect() as conn:
            for item in items:
                conn.execute(
                    """
                    INSERT INTO volcano_directory (volcano_code, payload_json, fetched_at)
                    VALUES (?, ?, ?)
                    ON CONFLICT(volcano_code) DO UPDATE SET
                        payload_json = excluded.payload_json,
                        fetched_at = excluded.fetched_at
                    """,
                    (
                        item.volcano_code,
                        item.model_dump_json(),
                        item.fetched_at.isoformat(),
                    ),
                )

    def _load_token_state(self) -> tuple[str, datetime] | None:
        with self.db.connect() as conn:
            row = conn.execute("SELECT token, refreshed_at FROM magma_auth_state WHERE id = 1").fetchone()
        if row is None:
            return None
        return row["token"], datetime.fromisoformat(row["refreshed_at"])

    def _save_token_state(self, token: str, refreshed_at: datetime) -> None:
        with self.db.connect() as conn:
            conn.execute(
                """
                INSERT INTO magma_auth_state (id, token, refreshed_at)
                VALUES (1, ?, ?)
                ON CONFLICT(id) DO UPDATE SET
                    token = excluded.token,
                    refreshed_at = excluded.refreshed_at
                """,
                (token, refreshed_at.isoformat()),
            )

    def _is_within_poll_window(self, now: datetime) -> bool:
        if self._last_upstream_attempt is None:
            return False
        elapsed = (now - self._last_upstream_attempt).total_seconds()
        return elapsed < self.settings.magma_poll_interval_seconds

    def _is_cache_fresh(self, cached: MagmaStatusResponse, now: datetime) -> bool:
        age = (now - cached.fetched_at).total_seconds()
        return age <= self.settings.magma_cache_ttl_seconds

    async def _ensure_bearer_token(self, client: httpx.AsyncClient, now: datetime) -> str:
        if self.settings.magma_bearer_token:
            return self.settings.magma_bearer_token

        token_state = self._load_token_state()
        if token_state is not None:
            token, refreshed_at = token_state
            elapsed = (now - refreshed_at).total_seconds()
            if elapsed < self.settings.magma_token_refresh_min_seconds:
                return token

        if not (self.settings.magma_username and self.settings.magma_password):
            return ""

        login_url = f"{self.settings.magma_api_base_url.rstrip('/')}{self.settings.magma_api_login_path}"
        if "stakeholder" in self.settings.magma_api_login_path:
            response = await client.post(
                login_url,
                params={
                    "app_id": self.settings.magma_username,
                    "secret_key": self.settings.magma_password,
                },
            )
        else:
            response = await client.post(
                login_url,
                json={
                    "username": self.settings.magma_username,
                    "password": self.settings.magma_password,
                },
            )
        response.raise_for_status()
        data = response.json()
        token = str(data.get("token") or data.get("access_token") or "")
        if token:
            self._save_token_state(token, now)
        return token

    def _normalize_upstream_payload(self, raw: dict[str, Any], fetched_at: datetime) -> MagmaStatusResponse:
        # Format resmi MAGMA v2 VAR: {"data": [{"gunung_api": {...}, "laporan_terakhir": {...}}]}
        data_field = raw.get("data")
        if isinstance(data_field, list) and data_field and isinstance(data_field[0], dict) and "gunung_api" in data_field[0]:
            entry = data_field[0]
            ga = entry.get("gunung_api", {})
            lt = entry.get("laporan_terakhir", {}) or {}
            coords = ga.get("koordinat", {}) or {}
            status_int = int(ga.get("status") or 1)
            alert_level = STATUS_LABEL_MAP.get(status_int, f"Level {status_int}")

            visual = lt.get("visual") or {}
            summary = html.unescape(str(visual.get("deskripsi") or ga.get("deskripsi") or "")).strip()
            visual_other = html.unescape(str(visual.get("lainnya") or "")).strip() or None
            photo_url = str(visual.get("foto") or "").strip() or None
            klimatologi = lt.get("klimatologi") or {}
            climatology_summary = html.unescape(str(klimatologi.get("deskripsi") or "")).strip() or None
            elevation_m = float(ga["elevation"]) if ga.get("elevation") is not None else None
            reporter_name = str(lt.get("dibuat_oleh") or "").strip() or None

            rec_raw = str(lt.get("rekomendasi") or "")
            bullet_prefix = re.compile(r"^(?:\(\d+\)|\d+[.)]+|[A-Z]\.)\s*")
            recommendations = []
            for line in rec_raw.splitlines():
                cleaned = bullet_prefix.sub("", line.strip()).strip()
                if len(cleaned) >= 10:
                    recommendations.append(cleaned)

            gempa_raw = lt.get("gempa")
            seismic_items: list[str] = []
            if isinstance(gempa_raw, list):
                seismic_items = [str(g).strip() for g in gempa_raw if str(g).strip()][:4]
            elif isinstance(gempa_raw, dict):
                for k, v in gempa_raw.items():
                    if isinstance(v, list):
                        seismic_items.extend(str(x).strip() for x in v if str(x).strip())
                    elif isinstance(v, str) and v.strip():
                        seismic_items.append(f"{k}: {v.strip()}")
                seismic_items = seismic_items[:4]

            tanggal = str(lt.get("tanggal") or "").strip()
            published_at = None
            if tanggal:
                try:
                    published_at = datetime.fromisoformat(tanggal).replace(tzinfo=timezone.utc)
                except ValueError:
                    published_at = None

            return MagmaStatusResponse(
                source="MAGMA Indonesia, PVMBG",
                volcano_code=str(ga.get("code") or self.settings.magma_volcano_code),
                volcano_name=str(ga.get("nama") or "Gunung Api"),
                province=str(ga.get("deskripsi") or "").split("dengan posisi")[0].replace("Terletak di Kab/Kota ", "").strip(),
                alert_level=alert_level,
                alert_rank=status_int,
                latitude=float(coords["latitude"]) if coords.get("latitude") is not None else None,
                longitude=float(coords["longitude"]) if coords.get("longitude") is not None else None,
                summary=summary,
                visual_other=visual_other,
                climatology_summary=climatology_summary,
                elevation_m=elevation_m,
                reporter_name=reporter_name,
                seismic_items=seismic_items,
                recommendations=recommendations,
                hazard_radius_km=_extract_radius_km(recommendations),
                report_period=tanggal,
                report_url=str(entry.get("url") or "") or None,
                photo_url=photo_url,
                published_at=published_at,
                fetched_at=fetched_at,
                stale=False,
                is_simulation_fallback=False,
                disclaimer=OFFICIAL_DISCLAIMER,
                raw_reference_id=str(lt.get("noticenumber") or "") or None,
            )

        record = data_field if isinstance(data_field, dict) else raw
        if isinstance(data_field, list) and data_field:
            target = self.settings.magma_volcano_code.upper()
            matched = next(
                (
                    item
                    for item in data_field
                    if str(item.get("volcano_code") or item.get("ga_code") or "").upper() == target
                ),
                data_field[0],
            )
            record = matched

        published_raw = record.get("published_at") or record.get("var_tgl") or record.get("updated_at")
        published_at = None
        if isinstance(published_raw, str) and published_raw.strip():
            published_at = datetime.fromisoformat(published_raw.replace("Z", "+00:00"))

        recommendations_raw = record.get("recommendations") or record.get("var_rekomendasi") or []
        if isinstance(recommendations_raw, str):
            recommendations = [line.strip() for line in recommendations_raw.splitlines() if line.strip()]
        elif isinstance(recommendations_raw, list):
            recommendations = [str(item).strip() for item in recommendations_raw if str(item).strip()]
        else:
            recommendations = []

        radius_raw = record.get("hazard_radius_km")
        hazard_radius_km = float(radius_raw) if radius_raw is not None else None
        alert_level = str(record.get("alert_level") or record.get("cu_status") or "Tidak diketahui")

        return MagmaStatusResponse(
            source="MAGMA Indonesia, PVMBG",
            volcano_code=str(record.get("volcano_code") or self.settings.magma_volcano_code),
            volcano_name=str(record.get("volcano_name") or record.get("ga_nama_gapi") or "Merapi"),
            alert_level=alert_level,
            alert_rank=_alert_rank(alert_level),
            summary=str(record.get("summary") or record.get("var_ket") or ""),
            recommendations=recommendations,
            hazard_radius_km=hazard_radius_km,
            published_at=published_at,
            fetched_at=fetched_at,
            stale=False,
            is_simulation_fallback=False,
            disclaimer=OFFICIAL_DISCLAIMER,
            raw_reference_id=str(record.get("id") or record.get("var_id") or "") or None,
        )

    def _build_simulation_fallback(self, volcano_code: str, fetched_at: datetime) -> MagmaStatusResponse:
        return MagmaStatusResponse(
            source="Mode Offline / Cache Belum Tersedia",
            volcano_code=volcano_code,
            volcano_name=volcano_code.title(),
            alert_level="Status belum termuat",
            alert_rank=1,
            summary="Koneksi ke MAGMA Indonesia belum berhasil.",
            recommendations=[],
            hazard_radius_km=None,
            published_at=None,
            fetched_at=fetched_at,
            stale=True,
            is_simulation_fallback=True,
            disclaimer=OFFICIAL_DISCLAIMER,
        )

    async def get_all_volcanoes(self, force_refresh: bool = False) -> VolcanoDirectoryResponse:
        async with self._dir_lock:
            now = self._now()
            cached = self._load_directory_cache()
            if (
                not force_refresh
                and cached
                and all(item.latitude is not None for item in cached)
                and (now - cached[0].fetched_at).total_seconds() <= 300
            ):
                counts = _count_by_level(cached)
                return VolcanoDirectoryResponse(
                    total_count=len(cached),
                    counts_by_level=counts,
                    fetched_at=cached[0].fetched_at,
                    stale=False,
                    volcanoes=cached,
                )

            if self.settings.magma_api_base_url.strip():
                try:
                    async with httpx.AsyncClient(
                        timeout=self.settings.magma_request_timeout_seconds
                    ) as client:
                        token = await self._ensure_bearer_token(client, now)
                        headers = {"Authorization": f"Bearer {token}"} if token else {}
                        list_url = f"{self.settings.magma_api_base_url.rstrip('/')}/api/v2/volcano/list"
                        res = await client.get(list_url, headers=headers)
                        res.raise_for_status()
                        raw_list = res.json()
                        rows = raw_list.get("data", raw_list) if isinstance(raw_list, dict) else raw_list
                        items: list[VolcanoDirectoryItem] = []
                        for row in rows:
                            rank = int(row.get("ga_status") or 1)
                            items.append(
                                VolcanoDirectoryItem(
                                    volcano_code=str(row["ga_code"]).upper(),
                                    volcano_name=str(row["ga_nama_gapi"]),
                                    province=str(row.get("ga_prov_gapi") or ""),
                                    alert_level=STATUS_LABEL_MAP.get(rank, f"Level {rank}"),
                                    alert_rank=rank,
                                    latitude=float(row["ga_lat_gapi"]) if row.get("ga_lat_gapi") is not None else None,
                                    longitude=float(row["ga_lon_gapi"]) if row.get("ga_lon_gapi") is not None else None,
                                    report_url=str(row.get("url") or ""),
                                    fetched_at=now,
                                )
                            )
                        items.sort(key=lambda x: (-x.alert_rank, x.volcano_name))
                        self._save_directory_cache(items)
                        return VolcanoDirectoryResponse(
                            total_count=len(items),
                            counts_by_level=_count_by_level(items),
                            fetched_at=now,
                            stale=False,
                            volcanoes=items,
                        )
                except Exception:
                    if cached:
                        return VolcanoDirectoryResponse(
                            total_count=len(cached),
                            counts_by_level=_count_by_level(cached),
                            fetched_at=cached[0].fetched_at,
                            stale=True,
                            volcanoes=cached,
                        )

            if not self.settings.magma_public_web_enabled:
                return VolcanoDirectoryResponse(
                    total_count=len(cached),
                    counts_by_level=_count_by_level(cached),
                    fetched_at=cached[0].fetched_at if cached else now,
                    stale=True,
                    volcanoes=cached,
                )

            existing_coords = {
                item.volcano_code: (item.latitude, item.longitude)
                for item in cached
                if item.latitude is not None and item.longitude is not None
            }

            try:
                async with httpx.AsyncClient(timeout=15.0, follow_redirects=True) as client:
                    res = await client.get(MAGMA_ACTIVITY_URL)
                    res.raise_for_status()
                    items = parse_magma_directory_html(res.text, now)

                    missing_coords: list[VolcanoDirectoryItem] = []
                    for item in items:
                        if item.volcano_code in existing_coords:
                            lat, lon = existing_coords[item.volcano_code]
                            item.latitude = lat
                            item.longitude = lon
                        else:
                            missing_coords.append(item)

                    if missing_coords:
                        sem = asyncio.Semaphore(12)

                        async def fill_coords(target: VolcanoDirectoryItem) -> None:
                            async with sem:
                                try:
                                    rep = await client.get(target.report_url)
                                    if rep.status_code == 200:
                                        coords = _extract_coords(rep.text)
                                        if coords:
                                            target.latitude, target.longitude = coords
                                except Exception:
                                    pass

                        await asyncio.gather(*(fill_coords(it) for it in missing_coords))

                    items.sort(key=lambda x: (-x.alert_rank, x.volcano_name))
                    self._save_directory_cache(items)
                    return VolcanoDirectoryResponse(
                        total_count=len(items),
                        counts_by_level=_count_by_level(items),
                        fetched_at=now,
                        stale=False,
                        volcanoes=items,
                    )
            except Exception:
                return VolcanoDirectoryResponse(
                    total_count=len(cached),
                    counts_by_level=_count_by_level(cached),
                    fetched_at=cached[0].fetched_at if cached else now,
                    stale=True,
                    volcanoes=cached,
                )

    async def get_latest(
        self, force_refresh: bool = False, volcano_code: str | None = None
    ) -> MagmaStatusResponse:
        target_code = (volcano_code or self.settings.magma_volcano_code).upper()
        async with self._lock:
            now = self._now()
            cached_entry = self._load_cached(target_code)

            if cached_entry is not None:
                cached_status, is_official = cached_entry
                if cached_status.hazard_radius_km is None and cached_status.recommendations:
                    inferred = _extract_radius_km(cached_status.recommendations)
                    if inferred is not None:
                        cached_status = cached_status.model_copy(
                            update={"hazard_radius_km": inferred}
                        )
                if (
                    self._is_within_poll_window(now)
                    and cached_status.volcano_code.upper() == target_code
                    and (
                        cached_status.photo_url is not None
                        or not self.settings.magma_public_web_enabled
                    )
                ):
                    return cached_status.model_copy(
                        update={"stale": not self._is_cache_fresh(cached_status, now)}
                    )
                has_footer_leak = any(
                    "copyright" in r.lower() or "pusat vulkanologi" in r.lower()
                    for r in cached_status.recommendations
                )
                if (
                    not force_refresh
                    and self._is_cache_fresh(cached_status, now)
                    and is_official
                    and cached_status.latitude is not None
                    and cached_status.recommendations
                    and cached_status.photo_url is not None
                    and not has_footer_leak
                ):
                    return cached_status.model_copy(update={"stale": False})

            if self.settings.magma_api_base_url.strip():
                self._last_upstream_attempt = now
                try:
                    if self._http_client is not None:
                        status = await self._fetch_from_client(self._http_client, now, target_code)
                    else:
                        async with httpx.AsyncClient(
                            timeout=self.settings.magma_request_timeout_seconds
                        ) as client:
                            status = await self._fetch_from_client(client, now, target_code)
                    self._save_cached(status, is_official=True)
                    return status
                except Exception:
                    if cached_entry is not None and cached_entry[1]:
                        return cached_entry[0].model_copy(update={"stale": True})
                    fallback = self._build_simulation_fallback(target_code, now)
                    self._save_cached(fallback, is_official=False)
                    return fallback

            if self.settings.magma_public_web_enabled:
                self._last_upstream_attempt = now
                try:
                    directory = await self.get_all_volcanoes(force_refresh=False)
                    match = next(
                        (v for v in directory.volcanoes if v.volcano_code == target_code),
                        None,
                    )
                    if match is not None:
                        async with httpx.AsyncClient(timeout=15.0, follow_redirects=True) as client:
                            rep = await client.get(match.report_url)
                            rep.raise_for_status()
                            status = parse_magma_report_html(rep.text, match, now)
                            self._save_cached(status, is_official=True)
                            return status
                except Exception:
                    if cached_entry is not None and cached_entry[1]:
                        return cached_entry[0].model_copy(update={"stale": True})

            if cached_entry is not None and cached_entry[1]:
                return cached_entry[0].model_copy(update={"stale": True})
            fallback = self._build_simulation_fallback(target_code, now)
            self._last_upstream_attempt = now
            self._save_cached(fallback, is_official=False)
            return fallback

    async def _fetch_from_client(
        self, client: httpx.AsyncClient, now: datetime, volcano_code: str | None = None
    ) -> MagmaStatusResponse:
        token = await self._ensure_bearer_token(client, now)
        headers = {"Authorization": f"Bearer {token}"} if token else {}
        base = self.settings.magma_api_base_url.rstrip("/")
        path = self.settings.magma_api_latest_path
        code = (volcano_code or self.settings.magma_volcano_code).upper()
        if "/api/v2/volcano/var" in path:
            # Peta cepat jika caller masih memakai nama lengkap seperti MERAPI -> MER
            if len(code) > 3:
                cached_dir = self._load_directory_cache()
                match = next(
                    (v for v in cached_dir if v.volcano_name.upper() == code or v.volcano_code == code),
                    None,
                )
                if match is not None:
                    code = match.volcano_code
            url = f"{base}{path}/{code}"
            response = await client.get(url, headers=headers)
        else:
            url = f"{base}{path}"
            response = await client.get(
                url,
                params={"volcano": code},
                headers=headers,
            )
        response.raise_for_status()
        return self._normalize_upstream_payload(response.json(), now)


def _count_by_level(items: list[VolcanoDirectoryItem]) -> dict[str, int]:
    counts = {"Level IV": 0, "Level III": 0, "Level II": 0, "Level I": 0}
    for item in items:
        for key in counts:
            if key in item.alert_level:
                counts[key] += 1
                break
    return counts
