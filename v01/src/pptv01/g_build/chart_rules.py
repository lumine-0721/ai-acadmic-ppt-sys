# Adapted from cmudig/draco2 (MIT): declarative chart-encoding and mark-selection rules.
"""Draco 2 rule-based chart type selection (column / bar / line / pie / doughnut / scatter / table) (J3)."""

from __future__ import annotations

import re
from dataclasses import dataclass
from typing import Any, Mapping, Sequence

SUPPORTED_CHART_TYPES: tuple[str, ...] = ("column", "bar", "line", "pie", "doughnut", "scatter")
ALL_DATA_VISUAL_TYPES: tuple[str, ...] = (*SUPPORTED_CHART_TYPES, "table")

_YEAR_RE = re.compile(r"^(?:1[89]\d{2}|20\d{2}|2100)$")
_TIME_TOKEN_RE = re.compile(
    r"^(?:1[89]\d{2}|20\d{2})(?:[-/.](?:0?\d|1[0-2])(?:[-/.][0-3]?\d)?|[- ]?Q[1-4]|年(?:\d{1,2}月)?)?$"
    r"|^Q[1-4](?:\s*\d{4})?$"
    r"|^(?:Jan|Feb|Mar|Apr|May|Jun|Jul|Aug|Sep|Oct|Nov|Dec)(?:\s+\d{2,4})?$"
    r"|^\d{1,2}月$",
    re.I,
)
_SHARE_HINT_RE = re.compile(r"占比|份额|比例|构成|结构|分布占比|share|proportion|composition|breakdown|percentage|%", re.I)
_DOUGHNUT_HINT_RE = re.compile(r"环图|环形|甜甜圈|doughnut|donut", re.I)
_SCATTER_HINT_RE = re.compile(r"散点|相关|回归|分布关系|scatter|correlation|vs\.?\s", re.I)
_TABLE_HINT_RE = re.compile(r"明细表|对照表|精确数值|多维表|exact\s+values|lookup\s+table|table", re.I)


@dataclass(frozen=True)
class ChartSelection:
    chart_type: str  # "column" | "bar" | "line" | "pie" | "doughnut" | "scatter" | "table"
    draco_rule: str
    rationale: str


def _is_float_token(s: str) -> bool:
    try:
        float(s.strip())
        return True
    except ValueError:
        return False


def _is_time_series(categories: Sequence[str], data_kind: str = "") -> bool:
    if (data_kind or "").strip().lower() in ("time_series", "temporal", "trend"):
        return len(categories) >= 2
    if len(categories) < 3:
        return False
    hits = sum(1 for c in categories if _TIME_TOKEN_RE.match(str(c).strip()))
    return hits / len(categories) >= 0.8


def _is_bivariate_scatter(
    categories: Sequence[str],
    series: Sequence[Mapping[str, Any]],
    *,
    title: str = "",
    hint: str = "",
    data_kind: str = "",
) -> bool:
    if (data_kind or "").strip().lower() in ("scatter", "bivariate", "xy"):
        return True
    if series and isinstance(series[0].get("x_values"), list) and len(series[0]["x_values"]) >= 2:
        return True
    if len(categories) < 3:
        return False
    all_num = all(_is_float_token(str(c)) for c in categories)
    if not all_num:
        return False
    looks_like_years = all(_YEAR_RE.match(str(c).strip()) for c in categories)
    if looks_like_years:
        return False
    return bool(_SCATTER_HINT_RE.search(f"{title} {hint}"))


def select_chart_type(
    categories: Sequence[str],
    series: Sequence[Mapping[str, Any]],
    *,
    title: str = "",
    hint: str = "",
    data_kind: str = "",
    explicit_chart_type: str | None = None,
) -> ChartSelection:
    """Choose the best Draco 2 mark/chart type from data shape and semantics.

    Rules (adapted from cmudig/draco2, MIT):
      1. explicit_override: caller/file explicitly declared a supported chart_type.
      2. multidim_exact_table: >= 4 series with exact-value/table semantics -> table.
      3. bivariate_quantitative_scatter: 2 numeric variables (non-year X vs Y) -> scatter.
      4. temporal_line: chronological / time-series X axis -> line.
      5. part_of_whole_doughnut / part_of_whole_pie: 1 positive series, <= 6 slices summing ~100% (or share semantics) -> pie / doughnut.
      6. categorical_bar_long_or_many: categorical with > 6 categories or long labels (>= 10 chars) -> bar.
      7. categorical_column_default: compact categorical comparison -> column.
    """
    if explicit_chart_type:
        et = explicit_chart_type.strip().lower()
        if et in ALL_DATA_VISUAL_TYPES:
            return ChartSelection(
                chart_type=et,
                draco_rule="explicit_override",
                rationale=f"Dataset explicitly specifies chart_type={et!r}.",
            )

    cats = [str(c).strip() for c in categories]
    combined_hint = f"{title} {hint}".strip()

    # Rule 2: Multidimensional exact values -> table
    if len(series) >= 4 and (
        (data_kind or "").strip().lower() == "table" or bool(_TABLE_HINT_RE.search(combined_hint))
    ):
        return ChartSelection(
            chart_type="table",
            draco_rule="multidim_exact_table",
            rationale=f"{len(series)} series with exact/tabular semantics -> native table.",
        )

    # Rule 3: Two quantitative variables -> scatter
    if _is_bivariate_scatter(cats, series, title=title, hint=hint, data_kind=data_kind):
        return ChartSelection(
            chart_type="scatter",
            draco_rule="bivariate_quantitative_scatter",
            rationale="Two quantitative variables (numeric X vs Y) -> XY scatter plot.",
        )

    # Rule 4: Temporal sequence -> line
    if _is_time_series(cats, data_kind=data_kind):
        return ChartSelection(
            chart_type="line",
            draco_rule="temporal_line",
            rationale=f"Temporal X-axis ({len(cats)} time points) -> line chart.",
        )

    # Rule 5: Part-of-whole (single positive series, <= 6 items, sums ~100% or explicit share semantics)
    if len(series) == 1 and 2 <= len(cats) <= 6:
        vals: list[float] = []
        for v in series[0].get("values", []):
            try:
                vals.append(float(v))
            except (TypeError, ValueError):
                continue
        if vals and all(v > 0 for v in vals):
            total = sum(vals)
            near_100 = 99.0 <= total <= 101.0
            near_1 = 0.99 <= total <= 1.01
            share_hint = bool(_SHARE_HINT_RE.search(combined_hint)) or (data_kind or "").strip().lower() in ("part_of_whole", "share", "proportion")
            if near_100 or (near_1 and share_hint):
                if _DOUGHNUT_HINT_RE.search(combined_hint) or (data_kind or "").strip().lower() == "doughnut":
                    return ChartSelection(
                        chart_type="doughnut",
                        draco_rule="part_of_whole_doughnut",
                        rationale=f"Single positive part-of-whole series ({len(cats)} slices, sum={total:.1f}) -> doughnut chart.",
                    )
                return ChartSelection(
                    chart_type="pie",
                    draco_rule="part_of_whole_pie",
                    rationale=f"Single positive part-of-whole series ({len(cats)} slices, sum={total:.1f}) -> pie chart.",
                )

    # Rule 6: Categorical with > 6 categories or long labels -> horizontal bar
    max_label_len = max((len(c) for c in cats), default=0)
    if len(cats) > 6 or max_label_len >= 10:
        return ChartSelection(
            chart_type="bar",
            draco_rule="categorical_bar_long_or_many",
            rationale=f"Categorical comparison with {len(cats)} categories (max label len {max_label_len}) -> horizontal bar chart.",
        )

    # Rule 7: Default compact categorical comparison -> vertical column
    return ChartSelection(
        chart_type="column",
        draco_rule="categorical_column_default",
        rationale=f"Compact categorical comparison ({len(cats)} categories) -> clustered column chart.",
    )


UNKNOWN_LICENSE_LABEL = "许可：未知（未核实）"

_UNVERIFIED_LICENSE_TOKENS: frozenset[str] = frozenset(
    {"unknown", "unverified", "unspecified", "none", "n/a", "null", "未知", "未核实"}
)

# Strict word-boundary matcher for explicit open/standard licenses embedded inside a source string.
# Intentionally avoids bare substrings like "mit" (which falsely matched "Smithsonian" / "Limited")
# or standalone institution names like "MIT Energy Initiative".
_EMBEDDED_LICENSE_RE = re.compile(
    r"(?:"
    r"\bCC[\s\-]+(?:BY(?:[\s\-]+(?:SA|NC|ND|NC-SA|NC-ND))?(?:\s+\d+(?:\.\d+)?)?|0(?:\s+1\.0)?)\b"
    r"|\bCC0\b"
    r"|\bPublic\s+Domain\b"
    r"|\bMIT\s+License\b"
    r"|\bApache(?:[\s\-]+2\.0|\s+License)\b"
    r"|\bBSD(?:[\s\-]+(?:2|3)[\s\-]+Clause|\s+License)\b"
    r"|\bODbL\b"
    r"|公有领域"
    r"|知识共享"
    r")",
    re.I,
)


def format_chart_source_with_audit(source_name: str, license_str: str = "") -> tuple[str, bool]:
    """Format visible chart attribution line without ever fabricating an unverified license.

    Returns ``(formatted_line, license_missing)``. When ``license_str`` is blank/unverified
    and no explicit license appears in ``source_name`` (whether or not ``source_name`` already
    starts with ``数据来源：``), appends ``（许可：未知（未核实））`` and returns
    ``license_missing=True``.
    """
    raw_name = (source_name or "").strip() or "公开数据集"
    body = raw_name[len("数据来源：") :].strip() if raw_name.startswith("数据来源：") else raw_name
    body = body or "公开数据集"

    lic = (license_str or "").strip()
    if lic.casefold() in _UNVERIFIED_LICENSE_TOKENS:
        lic = ""

    if lic:
        if lic.casefold() not in body.casefold():
            return f"数据来源：{body}（{lic}）", False
        return f"数据来源：{body}", False

    if UNKNOWN_LICENSE_LABEL in body:
        return f"数据来源：{body}", True

    if _EMBEDDED_LICENSE_RE.search(body):
        return f"数据来源：{body}", False

    return f"数据来源：{body}（{UNKNOWN_LICENSE_LABEL}）", True


def format_chart_source_line(source_name: str, license_str: str = "") -> str:
    """Format visible chart attribution line (never fabricates a license when empty)."""
    line, _missing = format_chart_source_with_audit(source_name, license_str)
    return line
