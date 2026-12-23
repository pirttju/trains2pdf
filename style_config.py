"""
style_config.py - Loads page geometry, colors, fonts, and dimensions from JSON.

Default definitions live in `style.json`. Call `load_style(path)` (or pass `--style`
on the CLI) to apply a custom JSON style file. Custom files may be complete copies
of `style.json` or partial overrides merged on top of `style.json`.
"""
import copy
import json
import os
from typing import Any, Dict, List, Optional

from reportlab.lib.colors import HexColor
from reportlab.lib.units import cm
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont

STYLE_FILE = os.path.join(os.path.dirname(
    os.path.abspath(__file__)), "style.json")
ACTIVE_STYLE_FILE: Optional[str] = None
ACTIVE_STYLE_DATA: Dict[str, Any] = {}

_REQUIRED_SECTIONS = (
    "page",
    "margins",
    "cover",
    "map",
    "timetable",
    "other_pages",
    "notes",
    "colors",
    "exceptions",
    "logos",
    "fonts",
)


def _read_json(path: str) -> Dict[str, Any]:
    if not os.path.exists(path):
        raise FileNotFoundError(f"Could not find style file '{path}'.")
    with open(path, encoding="utf-8") as f:
        data = json.load(f)
    if not isinstance(data, dict):
        raise ValueError(
            f"Style file '{path}' must contain a JSON object at top level.")
    return data


def _resolve_path(value: Optional[str], base_dir: str) -> Optional[str]:
    if not value:
        return None
    if os.path.isabs(value):
        return value
    return os.path.normpath(os.path.join(base_dir, value))


def _resolve_style_paths(raw: Dict[str, Any], base_dir: str) -> Dict[str, Any]:
    """Resolve relative asset paths against the directory of the JSON file defining them."""
    data = copy.deepcopy(raw)

    cover = data.get("cover")
    if isinstance(cover, dict) and "image_path" in cover:
        cover["image_path"] = _resolve_path(cover["image_path"], base_dir)

    map_cfg = data.get("map")
    if isinstance(map_cfg, dict) and "path" in map_cfg:
        map_cfg["path"] = _resolve_path(map_cfg["path"], base_dir)

    logos = data.get("logos")
    if isinstance(logos, dict):
        if "dir" in logos:
            logos["dir"] = _resolve_path(logos["dir"], base_dir)
        files = logos.get("files")
        if isinstance(files, dict):
            resolved_files: Dict[str, List[str]] = {}
            for ttype, entry in files.items():
                if isinstance(entry, str):
                    resolved = _resolve_path(entry, base_dir)
                    resolved_files[ttype] = [resolved] if resolved else []
                elif isinstance(entry, list):
                    resolved_files[ttype] = [
                        p for p in (_resolve_path(x, base_dir) for x in entry) if p
                    ]
                else:
                    raise ValueError(
                        f"Style key 'logos.files.{ttype}' must be a path string or list of strings."
                    )
            logos["files"] = resolved_files

    fonts = data.get("fonts")
    if isinstance(fonts, dict):
        has_dir = "dir" in fonts and bool(fonts["dir"])
        if "dir" in fonts:
            fonts["dir"] = _resolve_path(fonts["dir"], base_dir)
        # If files are specified without a directory in the same file, resolve them
        # relative to this JSON file so overrides do not inherit an unrelated directory.
        files = fonts.get("files")
        if isinstance(files, dict) and not has_dir:
            fonts["files"] = {
                name: _resolve_path(fn, base_dir) for name, fn in files.items()
            }

    return data


def _deep_merge(base: Dict[str, Any], override: Dict[str, Any], prefix: str = "") -> Dict[str, Any]:
    merged = copy.deepcopy(base)
    for key, val in override.items():
        path = f"{prefix}.{key}" if prefix else key
        if key in merged and isinstance(merged[key], dict) and isinstance(val, dict):
            merged[key] = _deep_merge(merged[key], val, path)
        elif key in merged and isinstance(merged[key], dict) and not isinstance(val, dict):
            raise ValueError(f"Style section '{path}' must be a JSON object.")
        else:
            merged[key] = copy.deepcopy(val)
    return merged


def _parse_hex_color(value: Any, name: str) -> HexColor:
    if not isinstance(value, str):
        raise ValueError(
            f"Color '{name}' must be a hex string (e.g. '#ED1C24').")
    try:
        return HexColor(value)
    except Exception as exc:
        raise ValueError(f"Invalid hex color for '{name}': {value!r}") from exc


def _require_section(data: Dict[str, Any], section: str) -> Dict[str, Any]:
    val = data.get(section)
    if not isinstance(val, dict):
        raise ValueError(
            f"Style is missing required object section '{section}'.")
    return val


def _register_fonts(font_dir: Optional[str], font_files: Dict[str, str]) -> bool:
    if not font_files:
        return False
    try:
        registered = set(pdfmetrics.getRegisteredFontNames())
        for name, fn in font_files.items():
            if not fn:
                raise ValueError(f"Empty font path for '{name}'.")
            full_path = fn if os.path.isabs(
                fn) else os.path.join(font_dir or "", fn)
            if name not in registered:
                pdfmetrics.registerFont(TTFont(name, full_path))
        return True
    except Exception as exc:
        print(
            f"[WARN] Custom fonts not available ({exc}); using fallback fonts.")
        return False


def _apply_style(data: Dict[str, Any], source_path: str) -> Dict[str, Any]:
    for section in _REQUIRED_SECTIONS:
        _require_section(data, section)

    page = data["page"]
    margins = data["margins"]
    cover = data["cover"]
    map_cfg = data["map"]
    tt = data["timetable"]
    other = data["other_pages"]
    notes = data["notes"]
    colors = data["colors"]
    exc = data["exceptions"]
    logos = data["logos"]
    fonts = data["fonts"]

    page_w = float(page["width_cm"]) * cm
    page_h = float(page["height_cm"]) * cm
    if page_w <= 0 or page_h <= 0:
        raise ValueError(
            "Page dimensions ('page.width_cm', 'page.height_cm') must be > 0.")

    margin_left = float(margins["left"])
    margin_right = float(margins["right"])
    margin_top = float(margins["top"])
    margin_bottom = float(margins["bottom"])
    content_w = page_w - margin_left - margin_right
    content_h = page_h - margin_top - margin_bottom
    if content_w <= 0 or content_h <= 0:
        raise ValueError("Margins leave no usable page content area.")

    recolor = logos.get("recolor")
    if recolor is not None:
        _parse_hex_color(recolor, "logos.recolor")

    footnote_style = exc["footnote_style"]
    if footnote_style not in ("circle", "square"):
        raise ValueError(
            f"Style key 'exceptions.footnote_style' must be 'circle' or 'square', got {footnote_style!r}."
        )
    footnote_line_style = exc["footnote_line_style"]
    if footnote_line_style not in ("none", "wavy", "curved"):
        raise ValueError(
            "Style key 'exceptions.footnote_line_style' must be 'none', 'wavy', or 'curved', "
            f"got {footnote_line_style!r}."
        )
    footnote_square_size = float(exc["footnote_square_size"])
    if footnote_square_size <= 0:
        raise ValueError(
            "Style key 'exceptions.footnote_square_size' must be > 0.")
    footnote_time_gap = float(exc["footnote_time_gap"])
    if footnote_time_gap < 0:
        raise ValueError(
            "Style key 'exceptions.footnote_time_gap' must be >= 0.")
    footnote_line_width = float(exc["footnote_line_width"])
    if footnote_line_width <= 0:
        raise ValueError(
            "Style key 'exceptions.footnote_line_width' must be > 0.")
    footnote_line_amplitude = float(exc["footnote_line_amplitude"])
    if footnote_line_amplitude < 0:
        raise ValueError(
            "Style key 'exceptions.footnote_line_amplitude' must be >= 0.")
    footnote_line_wavelength = float(exc["footnote_line_wavelength"])
    if footnote_line_wavelength <= 0:
        raise ValueError(
            "Style key 'exceptions.footnote_line_wavelength' must be > 0.")
    footnote_line_inset = float(exc["footnote_line_inset"])

    logo_dir = logos.get("dir")
    logo_types = logos.get("train_types", [])
    logo_exts = logos.get("extensions", [])
    logo_files_map: Dict[str, List[str]] = {}
    if logo_dir:
        for ttype in logo_types:
            logo_files_map[ttype] = [
                os.path.join(logo_dir, f"{ttype}.{ext}") for ext in logo_exts
            ]
    for ttype, paths in (logos.get("files") or {}).items():
        if paths:
            logo_files_map[ttype] = list(paths)

    font_dir = fonts.get("dir")
    font_files = dict(fonts.get("files") or {})
    roles = fonts["roles"]
    fallback = fonts["fallback"]
    selected_fonts = roles if _register_fonts(
        font_dir, font_files) else fallback

    globals().update({
        "ACTIVE_STYLE_FILE": source_path,
        "ACTIVE_STYLE_DATA": copy.deepcopy(data),

        # page geometry
        "PAGE_WIDTH": page_w,
        "PAGE_HEIGHT": page_h,
        "MARGIN_LEFT": margin_left,
        "MARGIN_RIGHT": margin_right,
        "MARGIN_TOP": margin_top,
        "MARGIN_BOTTOM": margin_bottom,
        "CONTENT_WIDTH": content_w,
        "CONTENT_HEIGHT": content_h,

        # cover page
        "COVER_IMAGE_PATH": cover.get("image_path"),
        "COVER_PADDING_X": float(cover["padding_x"]),
        "COVER_PADDING_Y": float(cover["padding_y"]),
        "TITLE_FONT_SIZE": float(cover["title_font_size"]),
        "SUBTITLE_FONT_SIZE": float(cover["subtitle_font_size"]),

        # map page
        "MAP_PATH": map_cfg.get("path"),
        "MAP_PADDING_TOP": float(map_cfg["padding_top"]),
        "MAP_PADDING_BOTTOM": float(map_cfg["padding_bottom"]),
        "MAP_BORDER_WIDTH": float(map_cfg["border_width"]),
        "MAP_INNER_PADDING": float(map_cfg["inner_padding"]),
        "MAP_FIT_BORDER_TO_MAP": bool(map_cfg["fit_border_to_map"]),
        "MAP_SUBTITLE_SIZE": float(map_cfg["subtitle_size"]),
        "MAP_SUBTITLE_GAP": float(map_cfg["subtitle_gap"]),

        # timetable geometry (pt)
        "BANNER_HEIGHT": float(tt["banner_height"]),
        "BANNER_OUTER_RULE": float(tt["banner_outer_rule"]),
        "BANNER_INNER_RULE": float(tt["banner_inner_rule"]),
        "BANNER_NUMBER_SIZE": float(tt["banner_number_size"]),
        "BANNER_TITLE_SIZE": float(tt["banner_title_size"]),
        "STATION_COL_WIDTH": float(tt["station_col_width"]),
        "KM_RIGHT": float(tt["km_right"]),
        "NAME_X": float(tt["name_x"]),
        "TRAIN_COL_PITCH": float(tt["train_col_pitch"]),
        "HEADER_HEIGHT": float(tt["header_height"]),
        "ROW_PITCH": float(tt["row_pitch"]),
        "FIRST_BASELINE_BELOW_RULE": float(tt["first_baseline_below_rule"]),
        "BLOCK_RULE_BELOW_BASELINE": float(tt["block_rule_below_baseline"]),
        "BASELINE_BELOW_BLOCK_RULE": float(tt["baseline_below_block_rule"]),
        "TEXT_SIZE": float(tt["text_size"]),
        "CLASS_SIZE": float(tt["class_size"]),
        "ICON_SIZE": float(tt["icon_size"]),
        "DOT_PITCH": float(tt["dot_pitch"]),
        "DOT_GAP_AFTER_NAME": float(tt["dot_gap_after_name"]),
        "DOT_LAST_FROM_COLUMN": float(tt["dot_last_from_column"]),
        "ARRIVAL_O_AFTER_DOT": float(tt["arrival_o_after_dot"]),
        "RULE_BLOCK": float(tt["rule_block"]),
        "RULE_HEADER": float(tt["rule_header"]),
        "RULE_TABLE_END": float(tt["rule_table_end"]),
        "PASS_LINE_WIDTH": float(tt["pass_line_width"]),
        "PAGE_NUMBER_SIZE": float(tt["page_number_size"]),
        "TABLE_STACK_GAP": float(tt["table_stack_gap"]),
        "CONTINUED_TABLE_GAP": float(tt["continued_table_gap"]),

        # other pages
        "HEADING_SIZE": float(other["heading_size"]),
        "TOC_SIZE": float(other["toc_size"]),
        "TOC_ROW_PITCH": float(other["toc_row_pitch"]),
        "INDEX_SIZE": float(other["index_size"]),
        "INDEX_ROW_PITCH": float(other["index_row_pitch"]),
        "SYMBOLS_SIZE": float(other["symbols_size"]),

        # notes page
        "NOTES_LINE_PITCH": float(notes["line_pitch"]),
        "NOTES_LINE_WIDTH": float(notes["line_width"]),
        "NOTES_GAP_TOP": float(notes["gap_top"]),
        "NOTES_MARGIN_BOTTOM": float(notes["margin_bottom"]),

        # colors
        "COLOR_COVER_TITLE_BG": _parse_hex_color(colors["cover_title_bg"], "colors.cover_title_bg"),
        "COLOR_COVER_TITLE": _parse_hex_color(colors["cover_title"], "colors.cover_title"),
        "COLOR_COVER_SUBTITLE": _parse_hex_color(colors["cover_subtitle"], "colors.cover_subtitle"),
        "COLOR_BANNER_BG": _parse_hex_color(colors["banner_bg"], "colors.banner_bg"),
        "COLOR_FEEDER_RED": _parse_hex_color(colors["feeder_red"], "colors.feeder_red"),
        "COLOR_GRID_LINE": _parse_hex_color(colors["grid_line"], "colors.grid_line"),
        "COLOR_LIGHT_LINE": _parse_hex_color(colors["light_line"], "colors.light_line"),
        "COLOR_TEXT_BLACK": _parse_hex_color(colors["text_black"], "colors.text_black"),
        "COLOR_TOC_TINT": _parse_hex_color(colors["toc_tint"], "colors.toc_tint"),
        "COLOR_WHITE": _parse_hex_color(colors["white"], "colors.white"),
        "COLOR_HATCH": _parse_hex_color(colors["hatch"], "colors.hatch"),
        "COLOR_EXCEPTION_OUTLINE": _parse_hex_color(
            colors["exception_outline"], "colors.exception_outline"
        ),
        "COLOR_FOOTNOTE_MARK_BG": _parse_hex_color(
            colors["footnote_mark_bg"], "colors.footnote_mark_bg"
        ),
        "COLOR_FOOTNOTE_MARK_TEXT": _parse_hex_color(
            colors["footnote_mark_text"], "colors.footnote_mark_text"
        ),
        "COLOR_FOOTNOTE_LINE": _parse_hex_color(
            colors["footnote_line"], "colors.footnote_line"
        ),

        # exception columns / badges / logos
        "SHOW_HATCH": bool(exc["show_hatch"]),
        "HATCH_SPACING": float(exc["hatch_spacing"]),
        "HATCH_WIDTH": float(exc["hatch_width"]),
        "EXCEPTION_OUTLINE_WIDTH": float(exc["outline_width"]),
        "EXCEPTION_INSET": float(exc["inset"]),
        "TRAIN_TYPE_SIZE": float(exc["train_type_size"]),
        "STYLED_TRAIN_TYPES": set(exc["styled_train_types"]),
        "BADGE_TRAIN_TYPES": set(exc["badge_train_types"]),
        "BADGE_HEIGHT": float(exc["badge_height"]),
        "BADGE_RADIUS": float(exc["badge_radius"]),
        "BADGE_TEXT_SIZE": float(exc["badge_text_size"]),
        "FOOTNOTE_MARK_RADIUS": float(exc["footnote_mark_radius"]),
        "FOOTNOTE_STYLE": footnote_style,
        "FOOTNOTE_SQUARE_SIZE": footnote_square_size,
        "FOOTNOTE_TIME_GAP": footnote_time_gap,
        "FOOTNOTE_LINE_STYLE": footnote_line_style,
        "FOOTNOTE_LINE_WIDTH": footnote_line_width,
        "FOOTNOTE_LINE_AMPLITUDE": footnote_line_amplitude,
        "FOOTNOTE_LINE_WAVELENGTH": footnote_line_wavelength,
        "FOOTNOTE_LINE_INSET": footnote_line_inset,
        "LOGO_DIR": logo_dir,
        "LOGO_HEIGHT": float(logos["height"]),
        "LOGO_RECOLOR": recolor,
        "TRAIN_TYPE_LOGO_FILES": logo_files_map,

        # fonts
        "_FONT_DIR": font_dir,
        "_FONTS": font_files,
        "FONT_BODY": selected_fonts["body"],
        "FONT_BODY_BOLD": selected_fonts["body_bold"],
        "FONT_CONDENSED": selected_fonts["condensed"],
        "FONT_CONDENSED_BOLD": selected_fonts["condensed_bold"],
        "FONT_CONDENSED_BOLD_ITALIC": selected_fonts["condensed_bold_italic"],
    })
    return data


def load_style(path: Optional[str] = None) -> Dict[str, Any]:
    """Load style definitions from JSON.

    When `path` is omitted or points to `STYLE_FILE`, loads `style.json`.
    Otherwise deep-merges `path` on top of `style.json`, so custom files can
    specify either a full style definition or only the keys they override.
    """
    base_abs = os.path.abspath(STYLE_FILE)
    base_raw = _read_json(base_abs)
    merged = _resolve_style_paths(base_raw, os.path.dirname(base_abs))
    target_abs = os.path.abspath(path) if path else base_abs

    if target_abs != base_abs:
        override_raw = _read_json(target_abs)
        override = _resolve_style_paths(
            override_raw, os.path.dirname(target_abs))
        merged = _deep_merge(merged, override)

    return _apply_style(merged, target_abs)


load_style()
