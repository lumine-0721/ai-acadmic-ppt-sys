from .capacity import (
    FitResult,
    LAYOUT_CAPACITY_SPECS,
    LayoutCapacitySpec,
    SlotCapacity,
    estimate_slot_capacity,
    estimate_text_height_in,
    fit_text_to_box,
    get_layout_capacity,
    wrap_mixed_text,
)
from .catalog import (
    CATALOG_LAYOUT_IDS,
    CatalogLayoutSpec,
    CatalogSlotSpec,
    CatalogValidationError,
    format_catalog_for_prompt,
    get_catalog_layout,
    load_catalog,
)
from .layouts import (
    CANONICAL_LAYOUT_IDS,
    LEGACY_LAYOUT_ID,
    MAX_PLACEHOLDER_AREA_RATIO,
    compile_layout,
    eligible_layouts_for_page,
    has_sourced_numeric_fact,
    is_comparison_eligible,
    is_timeline_eligible,
    max_realizable_distinct_layouts,
    normalize_layout_id,
    select_deck_layouts,
    slide_content_area_in2,
)
from .preview import WATERMARK_TEXT, render_schematic_preview
from .select import LAYOUT_SELECTION_ARTIFACT, LayoutSelectionResult, PageLayoutChoice, rule_select_layouts, select_deck_layouts_ls
from .stage import ARTIFACT, LayoutRuleError, run_stage_f
from .validate import MIN_FONT_PT, validate_page_design, validate_page_geometry

__all__ = [
    "ARTIFACT",
    "CANONICAL_LAYOUT_IDS",
    "FitResult",
    "LAYOUT_CAPACITY_SPECS",
    "LEGACY_LAYOUT_ID",
    "LayoutCapacitySpec",
    "LayoutRuleError",
    "MAX_PLACEHOLDER_AREA_RATIO",
    "MIN_FONT_PT",
    "SlotCapacity",
    "WATERMARK_TEXT",
    "eligible_layouts_for_page",
    "estimate_slot_capacity",
    "estimate_text_height_in",
    "fit_text_to_box",
    "get_layout_capacity",
    "has_sourced_numeric_fact",
    "is_comparison_eligible",
    "is_timeline_eligible",
    "max_realizable_distinct_layouts",
    "normalize_layout_id",
    "render_schematic_preview",
    "run_stage_f",
    "select_deck_layouts",
    "slide_content_area_in2",
    "validate_page_design",
    "validate_page_geometry",
    "wrap_mixed_text",
]
