# Open-data clients for Our World in Data (CC BY 4.0) and World Bank Open Data (CC BY 4.0).
"""Structured dataset retrieval clients for Stage D (J3): Our World in Data & World Bank API."""

from __future__ import annotations

import csv
import io
import re
import time
from dataclasses import dataclass, field
from typing import Any, Mapping, Sequence

import httpx

from pptv01.contracts import SourceCall
from pptv01.retrieval.backends import BackendError, sanitize_url

from .sources import now

OWID_SEARCH_API = "https://ourworldindata.org/api/search"
OWID_GRAPHER_BASE = "https://ourworldindata.org/grapher"
WORLDBANK_API_BASE = "https://api.worldbank.org/v2"
OPEN_DATA_LICENSE = "CC BY 4.0"

_CJK_RE = re.compile(r"[\u3400-\u9fff]")
_WB_CODE_RE = re.compile(r"\b([A-Z]{2,3}\.[A-Z0-9]+(?:\.[A-Z0-9]+){1,4})\b")

# Country/region ISO-3 mapping for query parsing (pure identifier normalization, zero data values)
_COUNTRY_ALIASES: tuple[tuple[str, str, str], ...] = (
    ("中国", "CHN", "China"),
    ("china", "CHN", "China"),
    ("美国", "USA", "United States"),
    ("united states", "USA", "United States"),
    ("usa", "USA", "United States"),
    ("印度", "IND", "India"),
    ("india", "IND", "India"),
    ("日本", "JPN", "Japan"),
    ("japan", "JPN", "Japan"),
    ("德国", "DEU", "Germany"),
    ("germany", "DEU", "Germany"),
    ("英国", "GBR", "United Kingdom"),
    ("united kingdom", "GBR", "United Kingdom"),
    ("欧盟", "EUU", "European Union"),
    ("european union", "EUU", "European Union"),
    ("全球", "WLD", "World"),
    ("世界", "WLD", "World"),
    ("world", "WLD", "World"),
    ("global", "WLD", "World"),
)

# Public World Bank WDI indicator directory (code + title + search terms; ALL numeric data fetched live from API)
_WB_INDICATOR_CATALOG: tuple[dict[str, Any], ...] = (
    {
        "code": "SP.URB.TOTL.IN.ZS",
        "title": "Urban population (% of total population)",
        "terms": ("urbanization", "urban population", "城镇化", "城市化", "城市人口", "城镇人口"),
    },
    {
        "code": "EN.GHG.CO2.MT.CE.AR5",
        "title": "Carbon dioxide (CO2) emissions excluding LULUCF (Mt CO2e)",
        "terms": ("co2", "carbon dioxide", "碳排放", "二氧化碳", "温室气体", "emissions"),
    },
    {
        "code": "EG.FEC.RNEW.ZS",
        "title": "Renewable energy consumption (% of total final energy consumption)",
        "terms": ("renewable", "clean energy", "可再生能源", "新能源", "清洁能源"),
    },
    {
        "code": "NY.GDP.PCAP.CD",
        "title": "GDP per capita (current US$)",
        "terms": ("gdp per capita", "人均gdp", "人均生产总值", "经济发展", "gdp"),
    },
    {
        "code": "SP.DYN.LE00.IN",
        "title": "Life expectancy at birth, total (years)",
        "terms": ("life expectancy", "预期寿命", "人均寿命", "健康寿命"),
    },
    {
        "code": "IT.NET.USER.ZS",
        "title": "Individuals using the Internet (% of population)",
        "terms": ("internet", "互联网普及", "网民", "数字化"),
    },
    {
        "code": "SE.TER.ENRR",
        "title": "School enrollment, tertiary (% gross)",
        "terms": ("tertiary education", "higher education", "高等教育", "大学入学率"),
    },
    {
        "code": "SP.POP.TOTL",
        "title": "Population, total",
        "terms": ("total population", "人口总数", "总人口", "人口增长"),
    },
)

# Bilingual query hints so Chinese topics reach OWID English search cleanly (zero numbers)
_ZH_TO_EN_DATASET_TERMS: tuple[tuple[str, str], ...] = (
    ("二氧化碳", "co2 emissions"),
    ("碳排放", "co2 emissions"),
    ("温室气体", "greenhouse gas emissions"),
    ("城镇化", "urbanization share urban population"),
    ("城市化", "urbanization share urban population"),
    ("可再生能源", "renewable energy share"),
    ("新能源", "renewable energy"),
    ("预期寿命", "life expectancy"),
    ("互联网", "internet users share"),
    ("人口", "population"),
    ("人均gdp", "gdp per capita"),
    ("温度", "temperature anomaly"),
    ("气温", "temperature anomaly"),
    ("热岛", "urban temperature"),
)


@dataclass(frozen=True)
class DatasetHit:
    provider: str  # "our_world_in_data" | "world_bank"
    identifier: str  # OWID grapher slug or World Bank indicator code
    title: str
    subtitle: str
    url: str
    country_iso: str = "WLD"
    entity_names: tuple[str, ...] = ()


@dataclass(frozen=True)
class FetchedDataset:
    provider: str
    identifier: str
    title: str
    source_name: str
    source_url: str
    license_or_terms: str
    attribution: str
    retrieved_at: str
    chart_payload: dict[str, Any]
    table_payload: dict[str, Any]
    unit: str = ""
    notes: list[str] = field(default_factory=list)


def extract_country_iso_and_entities(text: str) -> tuple[str, list[str]]:
    """Infer World Bank ISO-3 code and OWID entity names mentioned in a query string."""
    low = (text or "").casefold()
    iso = "WLD"
    entities: list[str] = []
    for alias, code, owid_name in _COUNTRY_ALIASES:
        if alias in low:
            if iso == "WLD" and code != "WLD":
                iso = code
            if owid_name not in entities:
                entities.append(owid_name)
    return iso, entities


def extract_year_range(text: str, default_min: int = 1990, default_max: int = 2025) -> tuple[int, int]:
    years = [int(y) for y in re.findall(r"\b(19\d{2}|20\d{2})\b", text or "")]
    if len(years) >= 2:
        return min(years), max(years)
    if len(years) == 1:
        return min(years[0], default_min), max(years[0], default_max)
    return default_min, default_max


def translate_dataset_query_to_en(query: str) -> str:
    """Build an ASCII/English search query for OWID when given Chinese keywords."""
    q = (query or "").strip()
    if not _CJK_RE.search(q):
        return q
    low = q.casefold()
    en_parts: list[str] = []
    # Preserve any existing ASCII tokens (e.g., CO2, GDP, 1990)
    ascii_toks = re.findall(r"[A-Za-z0-9][A-Za-z0-9._+-]*", q)
    if ascii_toks:
        en_parts.append(" ".join(ascii_toks))
    for zh, en in _ZH_TO_EN_DATASET_TERMS:
        if zh in low and en not in en_parts:
            en_parts.append(en)
    return " ".join(en_parts).strip() or q


def _http_get_with_retry(
    http: httpx.Client,
    url: str,
    *,
    params: Mapping[str, Any] | None = None,
    provider: str,
    retries: int = 2,
) -> httpx.Response:
    last_exc: Exception | None = None
    for attempt in range(max(1, retries)):
        try:
            resp = http.get(url, params=params)
        except httpx.HTTPError as exc:
            last_exc = exc
            if attempt + 1 < retries:
                time.sleep(0.3)
                continue
            raise BackendError(f"{provider}: network error fetching {sanitize_url(url)}: {type(exc).__name__}: {exc}") from exc
        if resp.status_code >= 500 and attempt + 1 < retries:
            time.sleep(0.3)
            continue
        if resp.status_code != 200:
            raise BackendError(f"{provider}: HTTP {resp.status_code} from {sanitize_url(str(resp.url))}")
        return resp
    raise BackendError(f"{provider}: failed to fetch {sanitize_url(url)}: {last_exc}")


def _downsample_indices(n: int, max_points: int) -> list[int]:
    """Select up to max_points evenly spaced indices always including first and last (zero interpolation)."""
    if n <= max_points or max_points < 2:
        return list(range(n))
    idxs = [round(i * (n - 1) / (max_points - 1)) for i in range(max_points)]
    return sorted(dict.fromkeys(idxs))


class OwidClient:
    """Our World in Data public search + Grapher CSV/metadata client (CC BY 4.0)."""

    def __init__(self, http: httpx.Client):
        self.http = http

    def search(self, query: str, *, limit: int = 5) -> tuple[list[DatasetHit], SourceCall]:
        en_q = translate_dataset_query_to_en(query)
        iso, entities = extract_country_iso_and_entities(query)
        params = {"q": en_q, "type": "charts", "hitsPerPage": str(max(1, min(limit, 10)))}
        t0 = time.monotonic()
        url = f"{OWID_SEARCH_API}?q={en_q}&type=charts&hitsPerPage={params['hitsPerPage']}"
        try:
            resp = _http_get_with_retry(self.http, OWID_SEARCH_API, params=params, provider="our_world_in_data")
            data = resp.json()
        except (BackendError, ValueError) as exc:
            sc = SourceCall(
                backend="our_world_in_data",
                purpose="dataset search",
                query=en_q,
                url=sanitize_url(url),
                status="error",
                hits=0,
                elapsed_s=round(time.monotonic() - t0, 3),
                attempts=1,
                error=str(exc)[:240],
            )
            raise BackendError(f"our_world_in_data search failed: {exc}") from exc

        results = data.get("results") or data.get("hits") or []
        hits: list[DatasetHit] = []
        for item in results[:limit]:
            if not isinstance(item, dict):
                continue
            slug = str(item.get("slug") or "").strip()
            title = str(item.get("title") or "").strip()
            if not slug or not title:
                continue
            hits.append(
                DatasetHit(
                    provider="our_world_in_data",
                    identifier=slug,
                    title=title,
                    subtitle=str(item.get("subtitle") or "").strip(),
                    url=str(item.get("url") or f"{OWID_GRAPHER_BASE}/{slug}").strip(),
                    country_iso=iso,
                    entity_names=tuple(entities),
                )
            )
        sc = SourceCall(
            backend="our_world_in_data",
            purpose="dataset search",
            query=en_q,
            url=sanitize_url(str(resp.url)),
            status="ok" if hits else "no_results",
            hits=len(hits),
            elapsed_s=round(time.monotonic() - t0, 3),
            attempts=1,
        )
        return hits, sc

    def fetch_chart(
        self,
        slug: str,
        *,
        entities: Sequence[str] = (),
        year_min: int = 1990,
        year_max: int = 2025,
        max_points: int = 12,
        max_series: int = 3,
    ) -> tuple[FetchedDataset, list[SourceCall]]:
        slug = slug.strip().strip("/")
        if not slug:
            raise BackendError("our_world_in_data: empty chart slug")
        calls: list[SourceCall] = []

        # 1. Fetch metadata JSON
        meta_url = f"{OWID_GRAPHER_BASE}/{slug}.metadata.json"
        t0 = time.monotonic()
        try:
            r_meta = _http_get_with_retry(self.http, meta_url, provider="our_world_in_data")
            meta = r_meta.json()
            calls.append(
                SourceCall(
                    backend="our_world_in_data",
                    purpose="dataset metadata",
                    query=slug,
                    url=sanitize_url(meta_url),
                    status="ok",
                    hits=1,
                    elapsed_s=round(time.monotonic() - t0, 3),
                    attempts=1,
                )
            )
        except (BackendError, ValueError) as exc:
            calls.append(
                SourceCall(
                    backend="our_world_in_data",
                    purpose="dataset metadata",
                    query=slug,
                    url=sanitize_url(meta_url),
                    status="error",
                    hits=0,
                    elapsed_s=round(time.monotonic() - t0, 3),
                    attempts=1,
                    error=str(exc)[:240],
                )
            )
            raise BackendError(f"our_world_in_data metadata failed for {slug}: {exc}") from exc

        # 2. Fetch CSV data
        csv_url = f"{OWID_GRAPHER_BASE}/{slug}.csv?useColumnShortNames=true"
        t1 = time.monotonic()
        try:
            r_csv = _http_get_with_retry(self.http, csv_url, provider="our_world_in_data")
            csv_text = r_csv.text
        except BackendError as exc:
            calls.append(
                SourceCall(
                    backend="our_world_in_data",
                    purpose="dataset csv",
                    query=slug,
                    url=sanitize_url(csv_url),
                    status="error",
                    hits=0,
                    elapsed_s=round(time.monotonic() - t1, 3),
                    attempts=1,
                    error=str(exc)[:240],
                )
            )
            raise

        rows = [r for r in csv.reader(io.StringIO(csv_text)) if any(c.strip() for c in r)]
        if len(rows) < 2 or len(rows[0]) < 4:
            calls.append(
                SourceCall(
                    backend="our_world_in_data",
                    purpose="dataset csv",
                    query=slug,
                    url=sanitize_url(csv_url),
                    status="no_results",
                    hits=0,
                    elapsed_s=round(time.monotonic() - t1, 3),
                    attempts=1,
                )
            )
            raise BackendError(f"our_world_in_data: CSV for {slug} has insufficient columns/rows")

        header = [h.strip() for h in rows[0]]
        metric_col = header[3]
        by_entity: dict[str, dict[int, float]] = {}
        for row in rows[1:]:
            if len(row) < 4:
                continue
            ent = row[0].strip()
            yr_s = row[2].strip()
            val_s = row[3].strip()
            if not ent or not yr_s.lstrip("-").isdigit() or not val_s:
                continue
            yr = int(yr_s)
            if yr < year_min or yr > year_max:
                continue
            try:
                val = float(val_s)
            except ValueError:
                continue
            by_entity.setdefault(ent, {})[yr] = val

        if not by_entity:
            raise BackendError(f"our_world_in_data: no numeric observations for {slug} in {year_min}-{year_max}")

        chart_meta = meta.get("chart") or {}
        cols_meta = meta.get("columns") or {}
        col_info = cols_meta.get(metric_col) if isinstance(cols_meta, dict) else None
        if not isinstance(col_info, dict) and isinstance(cols_meta, dict) and cols_meta:
            col_info = next(iter(cols_meta.values()))
        unit = str((col_info or {}).get("shortUnit") or (col_info or {}).get("unit") or "").strip()

        # Pick entities cleanly: explicit requested entities first, else World / chart default selection
        preferred: list[str] = []
        for e in entities:
            if e in by_entity and e not in preferred:
                preferred.append(e)
        if not preferred:
            for cand in ["World", *(chart_meta.get("selection") or []), "China", "United States", "India"]:
                if isinstance(cand, str) and cand in by_entity and cand not in preferred:
                    preferred.append(cand)
                if len(preferred) >= max_series:
                    break
        if not preferred:
            preferred = sorted(by_entity, key=lambda k: len(by_entity[k]), reverse=True)[:max_series]
        preferred = preferred[:max_series]

        # Intersect years across chosen entities so every plotted point is 100% genuine (never interpolated/zero-filled)
        common_years = sorted(set.intersection(*(set(by_entity[e].keys()) for e in preferred)))
        if len(common_years) < 2:
            # Fall back to the richest single requested/preferred entity
            best_e = max(preferred, key=lambda e: len(by_entity[e]))
            preferred = [best_e]
            common_years = sorted(by_entity[best_e].keys())
        if len(common_years) < 2:
            raise BackendError(f"our_world_in_data: fewer than 2 real observations for {slug}")

        keep_idx = _downsample_indices(len(common_years), max_points)
        chosen_years = [common_years[i] for i in keep_idx]
        labels = [str(y) for y in chosen_years]

        title = str(chart_meta.get("title") or slug.replace("-", " ").title()).strip()
        citation = str(chart_meta.get("citation") or "Our World in Data").strip()
        source_url = str(chart_meta.get("originalChartUrl") or f"{OWID_GRAPHER_BASE}/{slug}").strip()
        source_name = f"Our World in Data / {citation}" if "our world in data" not in citation.casefold() else citation
        attribution = f"{title} — {source_name} ({OPEN_DATA_LICENSE})"
        source_label = f"{source_name} ({OPEN_DATA_LICENSE})"

        series_list: list[dict[str, Any]] = []
        for ent in preferred:
            vals = [round(by_entity[ent][y], 4) for y in chosen_years]
            series_list.append({"name": ent, "values": vals, "source": source_label})

        table_cols = ["Year", *[f"{e} ({unit})" if unit else e for e in preferred]]
        table_rows = [[str(y), *[f"{by_entity[e][y]:g}" for e in preferred]] for y in chosen_years]

        calls.append(
            SourceCall(
                backend="our_world_in_data",
                purpose="dataset csv",
                query=slug,
                url=sanitize_url(csv_url),
                status="ok",
                hits=len(chosen_years) * len(preferred),
                elapsed_s=round(time.monotonic() - t1, 3),
                attempts=1,
            )
        )

        chart_payload = {
            "title": f"{title} ({unit})" if unit and unit not in title else title,
            "source": source_label,
            "source_name": source_name,
            "source_url": source_url,
            "license": OPEN_DATA_LICENSE,
            "data_kind": "time_series",
            "unit": unit,
            "labels": labels,
            "series": series_list,
        }
        table_payload = {
            "title": title,
            "source": source_label,
            "source_url": source_url,
            "license": OPEN_DATA_LICENSE,
            "columns": table_cols,
            "rows": table_rows,
        }
        return (
            FetchedDataset(
                provider="our_world_in_data",
                identifier=slug,
                title=title,
                source_name=source_name,
                source_url=source_url,
                license_or_terms=OPEN_DATA_LICENSE,
                attribution=attribution,
                retrieved_at=now(),
                chart_payload=chart_payload,
                table_payload=table_payload,
                unit=unit,
            ),
            calls,
        )


class WorldBankClient:
    """World Bank Open Data API v2 client (CC BY 4.0)."""

    def __init__(self, http: httpx.Client):
        self.http = http

    def search(self, query: str, *, country_iso: str | None = None) -> list[DatasetHit]:
        """Match query against World Bank WDI indicator codes (all numeric data fetched live from API)."""
        q = (query or "").strip()
        low = q.casefold()
        inferred_iso, entities = extract_country_iso_and_entities(q)
        iso = (country_iso or inferred_iso or "WLD").upper()
        hits: list[DatasetHit] = []
        seen: set[str] = set()

        for m in _WB_CODE_RE.finditer(q):
            code = m.group(1)
            if code not in seen:
                seen.add(code)
                hits.append(
                    DatasetHit(
                        provider="world_bank",
                        identifier=code,
                        title=f"World Bank Indicator {code}",
                        subtitle=f"World Bank WDI ({iso})",
                        url=f"{WORLDBANK_API_BASE}/country/{iso}/indicator/{code}?format=json",
                        country_iso=iso,
                        entity_names=tuple(entities),
                    )
                )

        for entry in _WB_INDICATOR_CATALOG:
            code = entry["code"]
            if code in seen:
                continue
            if any(term in low for term in entry["terms"]):
                seen.add(code)
                hits.append(
                    DatasetHit(
                        provider="world_bank",
                        identifier=code,
                        title=entry["title"],
                        subtitle=f"World Bank Open Data ({iso})",
                        url=f"{WORLDBANK_API_BASE}/country/{iso}/indicator/{code}?format=json",
                        country_iso=iso,
                        entity_names=tuple(entities),
                    )
                )
        return hits

    def fetch_indicator(
        self,
        indicator_code: str,
        *,
        country_iso: str = "WLD",
        year_min: int = 2000,
        year_max: int = 2024,
        max_points: int = 12,
    ) -> tuple[FetchedDataset, SourceCall]:
        code = indicator_code.strip()
        iso = (country_iso or "WLD").strip().upper()
        if not code:
            raise BackendError("world_bank: empty indicator code")
        url = f"{WORLDBANK_API_BASE}/country/{iso}/indicator/{code}"
        params = {"format": "json", "date": f"{year_min}:{year_max}", "per_page": "100"}
        full_url = f"{url}?format=json&date={year_min}:{year_max}&per_page=100"
        t0 = time.monotonic()
        try:
            resp = _http_get_with_retry(self.http, url, params=params, provider="world_bank")
            payload = resp.json()
        except (BackendError, ValueError) as exc:
            sc = SourceCall(
                backend="world_bank",
                purpose="dataset indicator",
                query=f"{iso}/{code}",
                url=sanitize_url(full_url),
                status="error",
                hits=0,
                elapsed_s=round(time.monotonic() - t0, 3),
                attempts=1,
                error=str(exc)[:240],
            )
            raise BackendError(f"world_bank fetch failed for {iso}/{code}: {exc}") from exc

        if not isinstance(payload, list) or len(payload) < 2 or not isinstance(payload[1], list):
            err_msg = ""
            if isinstance(payload, list) and payload and isinstance(payload[0], dict) and payload[0].get("message"):
                err_msg = str(payload[0]["message"])[:160]
            raise BackendError(f"world_bank: invalid response for {iso}/{code}: {err_msg or 'empty payload'}")

        obs_by_year: dict[int, float] = {}
        indicator_name = code
        country_name = iso
        for row in payload[1]:
            if not isinstance(row, dict):
                continue
            val = row.get("value")
            yr_s = str(row.get("date") or "").strip()
            if val is None or not yr_s.isdigit():
                continue
            try:
                fval = float(val)
            except (TypeError, ValueError):
                continue
            obs_by_year[int(yr_s)] = fval
            if isinstance(row.get("indicator"), dict) and row["indicator"].get("value"):
                indicator_name = str(row["indicator"]["value"]).strip()
            if isinstance(row.get("country"), dict) and row["country"].get("value"):
                country_name = str(row["country"]["value"]).strip()

        if len(obs_by_year) < 2:
            raise BackendError(f"world_bank: fewer than 2 non-null observations for {iso}/{code}")

        years_sorted = sorted(obs_by_year)
        keep_idx = _downsample_indices(len(years_sorted), max_points)
        chosen_years = [years_sorted[i] for i in keep_idx]
        labels = [str(y) for y in chosen_years]
        values = [round(obs_by_year[y], 4) for y in chosen_years]

        source_name = "World Bank Open Data"
        source_label = f"{source_name} ({OPEN_DATA_LICENSE})"
        title = f"{indicator_name} — {country_name}"
        attribution = f"{title}, {source_name} ({code}, {OPEN_DATA_LICENSE})"

        sc = SourceCall(
            backend="world_bank",
            purpose="dataset indicator",
            query=f"{iso}/{code}",
            url=sanitize_url(full_url),
            status="ok",
            hits=len(chosen_years),
            elapsed_s=round(time.monotonic() - t0, 3),
            attempts=1,
        )
        chart_payload = {
            "title": title,
            "source": source_label,
            "source_name": source_name,
            "source_url": full_url,
            "license": OPEN_DATA_LICENSE,
            "data_kind": "time_series",
            "labels": labels,
            "series": [{"name": country_name, "values": values, "source": source_label}],
        }
        table_payload = {
            "title": title,
            "source": source_label,
            "source_url": full_url,
            "license": OPEN_DATA_LICENSE,
            "columns": ["Year", f"{country_name} ({indicator_name})"],
            "rows": [[str(y), f"{obs_by_year[y]:g}"] for y in chosen_years],
        }
        return (
            FetchedDataset(
                provider="world_bank",
                identifier=f"{iso}:{code}",
                title=title,
                source_name=source_name,
                source_url=full_url,
                license_or_terms=OPEN_DATA_LICENSE,
                attribution=attribution,
                retrieved_at=now(),
                chart_payload=chart_payload,
                table_payload=table_payload,
            ),
            sc,
        )
