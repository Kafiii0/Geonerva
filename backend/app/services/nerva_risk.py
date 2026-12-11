from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from pydantic import BaseModel, Field


class FactorContribution(BaseModel):
    factor: str
    weight: float
    normalized_value: float | None
    contribution: float | None
    is_missing: bool


class ZoneVulnerability(BaseModel):
    zone_id: str
    zone_name: str
    node_id: str
    vulnerability_index: float
    priority_tier: str
    data_completeness: float
    missing_factors: list[str] = Field(default_factory=list)
    factors: list[FactorContribution]


class BpbdContact(BaseModel):
    agency: str
    phone: str
    emergency_number: str = "112 / 117 (BNPB)"


class RiskSummaryResponse(BaseModel):
    study_area: str
    formula: str
    weights: dict[str, float]
    data_status: str
    is_official_hazard_status: bool = False
    bpbd_contact: BpbdContact | None = None
    note: str = (
        "Indeks kerentanan deterministik untuk prioritas pendampingan, "
        "bukan status bahaya resmi PVMBG dan bukan prediksi Machine Learning."
    )
    zones: list[ZoneVulnerability]


_PROVINCE_BPBD_MAP: list[tuple[str, str, str]] = [
    ("yogyakarta", "BPBD DIY", "(0274) 555585"),
    ("jawa tengah", "BPBD Provinsi Jawa Tengah", "(024) 3519904"),
    ("jawa timur", "BPBD Provinsi Jawa Timur", "(031) 8550222"),
    ("jawa barat", "BPBD Provinsi Jawa Barat", "(022) 7310636"),
    ("banten", "BPBD Provinsi Banten", "(0254) 7913672"),
    ("bali", "BPBD Provinsi Bali", "(0361) 251177"),
    ("nusa tenggara barat", "BPBD Provinsi NTB", "(0370) 646972"),
    ("nusa tenggara timur", "BPBD Provinsi NTT", "(0380) 823873"),
    ("sulawesi utara", "BPBD Provinsi Sulawesi Utara", "(0431) 844252"),
    ("sulawesi tengah", "BPBD Provinsi Sulawesi Tengah", "(0451) 421170"),
    ("maluku utara", "BPBD Provinsi Maluku Utara", "(0921) 3121433"),
    ("maluku", "BPBD Provinsi Maluku", "(0911) 343723"),
    ("sumatera utara", "BPBD Provinsi Sumatera Utara", "(061) 8468400"),
    ("sumatera barat", "BPBD Provinsi Sumatera Barat", "(0751) 890720"),
    ("aceh", "BPBA Provinsi Aceh", "(0651) 34783"),
    ("jambi", "BPBD Provinsi Jambi", "(0741) 5913117"),
    ("bengkulu", "BPBD Provinsi Bengkulu", "(0736) 7325670"),
    ("lampung", "BPBD Provinsi Lampung", "(0721) 475215"),
]


def lookup_bpbd_contact(province: str) -> BpbdContact:
    lower = province.lower()
    for key, agency, phone in _PROVINCE_BPBD_MAP:
        if key in lower:
            return BpbdContact(agency=agency, phone=phone)
    return BpbdContact(agency="BNPB Pusat / Basarnas", phone="117 / 115")


def _classify_tier(score: float) -> str:
    if score >= 0.70:
        return "Tinggi"
    if score >= 0.45:
        return "Sedang"
    return "Rendah"


class NervaRiskService:
    """Menghitung Social Vulnerability Index deterministik beserta faktor dan data hilang."""

    def __init__(self, data_path: Path) -> None:
        self.data_path = data_path
        self._raw: dict[str, Any] = {}
        self.reload()

    def reload(self) -> None:
        with self.data_path.open("r", encoding="utf-8") as fh:
            self._raw = json.load(fh)
        weights = self._raw.get("metadata", {}).get("weights", {})
        weight_sum = sum(float(v) for v in weights.values())
        if abs(weight_sum - 1.0) > 1e-6:
            raise ValueError(f"Jumlah bobot NervaRisk harus 1.0, ditemukan {weight_sum}")

    def get_summary(self) -> RiskSummaryResponse:
        meta = self._raw.get("metadata", {})
        weights: dict[str, float] = {
            str(k): float(v) for k, v in meta.get("weights", {}).items()
        }

        zones_out: list[ZoneVulnerability] = []
        for zone in self._raw.get("zones", []):
            indicators: dict[str, float | None] = zone.get("indicators", {})
            missing: list[str] = []
            available_weight = 0.0
            raw_sum = 0.0

            for factor, w in weights.items():
                val = indicators.get(factor)
                if val is None:
                    missing.append(factor)
                else:
                    available_weight += w
                    raw_sum += w * float(val)

            # Normalisasi ulang hanya atas bobot faktor yang tersedia bila ada data hilang.
            score = round(raw_sum / available_weight, 4) if available_weight > 0 else 0.0
            completeness = round(available_weight, 4)

            factors_out: list[FactorContribution] = []
            for factor, w in weights.items():
                val = indicators.get(factor)
                if val is None:
                    factors_out.append(
                        FactorContribution(
                            factor=factor,
                            weight=w,
                            normalized_value=None,
                            contribution=None,
                            is_missing=True,
                        )
                    )
                else:
                    num_val = float(val)
                    effective_w = w / available_weight if available_weight > 0 else 0.0
                    factors_out.append(
                        FactorContribution(
                            factor=factor,
                            weight=w,
                            normalized_value=num_val,
                            contribution=round(effective_w * num_val, 4),
                            is_missing=False,
                        )
                    )

            zones_out.append(
                ZoneVulnerability(
                    zone_id=str(zone["zone_id"]),
                    zone_name=str(zone["zone_name"]),
                    node_id=str(zone["node_id"]),
                    vulnerability_index=score,
                    priority_tier=_classify_tier(score),
                    data_completeness=completeness,
                    missing_factors=missing,
                    factors=factors_out,
                )
            )

        zones_out.sort(key=lambda item: item.vulnerability_index, reverse=True)

        return RiskSummaryResponse(
            study_area=str(meta.get("study_area", "Merapi")),
            formula=str(meta.get("formula", "V = sum(w_i * x_i), sum(w_i) = 1.0")),
            weights=weights,
            data_status=str(meta.get("data_status", "SKENARIO STUDI SINTETIS")),
            bpbd_contact=lookup_bpbd_contact("Yogyakarta Jawa Tengah"),
            zones=zones_out,
        )

    def get_summary_for_volcano(
        self,
        volcano_code: str,
        volcano_name: str,
        province: str,
        alert_rank: int,
        hazard_radius_km: float,
        wind_direction_deg: float | None = None,
        precipitation_mm: float | None = None,
    ) -> RiskSummaryResponse:
        if volcano_code.upper() == "MER":
            return self.get_summary()

        meta = self._raw.get("metadata", {})
        weights: dict[str, float] = {
            str(k): float(v) for k, v in meta.get("weights", {}).items()
        }

        # Hitung skor kerentanan deterministik untuk 4 sektor lereng gunung terpilih
        # berdasarkan level aktivitas MAGMA, radius bahaya, arah angin, dan curah hujan.
        rank_base = min(1.0, max(0.2, alert_rank / 4.0))
        radius_factor = min(1.0, max(0.25, hazard_radius_km / 6.0))
        rain_factor = min(1.0, (precipitation_mm or 0.0) / 10.0)

        sectors = [
            ("utara", f"Lereng Utara {volcano_name}", 0.0),
            ("timur", f"Lereng Timur {volcano_name}", 90.0),
            ("selatan", f"Lereng Selatan {volcano_name}", 180.0),
            ("barat", f"Lereng Barat {volcano_name}", 270.0),
        ]

        zones_out: list[ZoneVulnerability] = []
        for idx, (sec_id, sec_name, sec_deg) in enumerate(sectors):
            wind_exposure = 0.35
            if wind_direction_deg is not None:
                # Angin bertiup DARI wind_direction_deg menuju (wind_direction_deg + 180) % 360
                downwind = (wind_direction_deg + 180.0) % 360.0
                diff = abs(((sec_deg - downwind + 180.0) % 360.0) - 180.0)
                wind_exposure = round(max(0.2, 1.0 - (diff / 180.0) * 0.75), 3)

            indicators: dict[str, float | None] = {}
            for factor in weights:
                f_low = factor.lower()
                if "hazard" in f_low or "proximity" in f_low or "jarak" in f_low:
                    indicators[factor] = round(min(1.0, 0.5 * rank_base + 0.3 * radius_factor + 0.2 * wind_exposure), 3)
                elif "rain" in f_low or "lahar" in f_low or "access" in f_low or "road" in f_low:
                    indicators[factor] = round(min(1.0, 0.4 * rank_base + 0.35 * wind_exposure + 0.25 * rain_factor), 3)
                elif "density" in f_low or "pop" in f_low:
                    indicators[factor] = round(min(1.0, 0.45 + 0.25 * rank_base + 0.05 * ((idx + 1) % 2)), 3)
                else:
                    indicators[factor] = round(min(1.0, 0.4 * rank_base + 0.3 * wind_exposure + 0.2 * radius_factor), 3)

            available_weight = sum(weights.values())
            raw_sum = sum(w * float(indicators[f] or 0.0) for f, w in weights.items())
            score = round(raw_sum / available_weight, 4) if available_weight > 0 else 0.0

            factors_out = [
                FactorContribution(
                    factor=f,
                    weight=w,
                    normalized_value=indicators[f],
                    contribution=round((w / available_weight) * float(indicators[f] or 0.0), 4)
                    if available_weight > 0
                    else 0.0,
                    is_missing=False,
                )
                for f, w in weights.items()
            ]

            zones_out.append(
                ZoneVulnerability(
                    zone_id=f"{volcano_code.lower()}-{sec_id}",
                    zone_name=sec_name,
                    node_id=f"{volcano_code.upper()}_{sec_id.upper()}",
                    vulnerability_index=score,
                    priority_tier=_classify_tier(score),
                    data_completeness=1.0,
                    missing_factors=[],
                    factors=factors_out,
                )
            )

        zones_out.sort(key=lambda item: item.vulnerability_index, reverse=True)
        return RiskSummaryResponse(
            study_area=f"{volcano_name} ({province})",
            formula=str(meta.get("formula", "V = sum(w_i * x_i), sum(w_i) = 1.0")),
            weights=weights,
            data_status="TERKINI (MAGMA + CUACA)",
            bpbd_contact=lookup_bpbd_contact(province),
            zones=zones_out,
        )
