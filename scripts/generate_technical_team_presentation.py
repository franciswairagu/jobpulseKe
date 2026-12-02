#!/usr/bin/env python3
"""Generate the editable JobPulse technical-team presentation."""

from __future__ import annotations

import argparse
from pathlib import Path

from pptx import Presentation
from pptx.dml.color import RGBColor
from pptx.enum.shapes import MSO_CONNECTOR, MSO_SHAPE
from pptx.enum.text import MSO_ANCHOR, PP_ALIGN
from pptx.util import Inches, Pt

ROOT = Path(__file__).resolve().parents[1]
DEFAULT_OUTPUT = ROOT / "JobPulse_Technical_Team_Presentation.pptx"

NAVY = RGBColor(16, 31, 60)
NAVY2 = RGBColor(23, 43, 76)
PANEL = RGBColor(28, 51, 84)
PANEL2 = RGBColor(34, 60, 94)
ORANGE = RGBColor(250, 81, 15)
PALE_ORANGE = RGBColor(255, 232, 220)
BLUE = RGBColor(75, 156, 226)
TEAL = RGBColor(66, 196, 177)
GOLD = RGBColor(245, 181, 73)
WHITE = RGBColor(248, 250, 253)
MUTED = RGBColor(182, 198, 219)
FAINT = RGBColor(129, 151, 180)
LINE = RGBColor(58, 81, 116)
GREEN = RGBColor(83, 195, 139)
RED = RGBColor(236, 119, 111)

SW, SH = 13.333, 7.5
FONT = "Aptos"
FONT_HEAD = "Aptos Display"


def inch(value: float):
    return Inches(value)


def set_background(slide, color=NAVY):
    fill = slide.background.fill
    fill.solid()
    fill.fore_color.rgb = color


def shape(slide, x, y, w, h, color, radius=True, line_color=None, line_width=1):
    kind = MSO_SHAPE.ROUNDED_RECTANGLE if radius else MSO_SHAPE.RECTANGLE
    item = slide.shapes.add_shape(kind, inch(x), inch(y), inch(w), inch(h))
    item.fill.solid()
    item.fill.fore_color.rgb = color
    if line_color:
        item.line.color.rgb = line_color
        item.line.width = Pt(line_width)
    else:
        item.line.fill.background()
    return item


def text(
    slide,
    x,
    y,
    w,
    h,
    content,
    size=16,
    color=WHITE,
    bold=False,
    align=PP_ALIGN.LEFT,
    valign=MSO_ANCHOR.TOP,
    font=FONT,
    margin=0,
):
    box = slide.shapes.add_textbox(inch(x), inch(y), inch(w), inch(h))
    tf = box.text_frame
    tf.clear()
    tf.word_wrap = True
    tf.margin_left = tf.margin_right = inch(margin)
    tf.margin_top = tf.margin_bottom = inch(margin)
    tf.vertical_anchor = valign
    p = tf.paragraphs[0]
    p.text = content
    p.alignment = align
    p.font.name = font
    p.font.size = Pt(size)
    p.font.bold = bold
    p.font.color.rgb = color
    return box


def rich_lines(slide, x, y, w, h, lines, size=14, color=MUTED, gap=8):
    box = slide.shapes.add_textbox(inch(x), inch(y), inch(w), inch(h))
    tf = box.text_frame
    tf.clear()
    tf.word_wrap = True
    tf.margin_left = tf.margin_right = 0
    tf.margin_top = tf.margin_bottom = 0
    for i, line in enumerate(lines):
        p = tf.paragraphs[0] if i == 0 else tf.add_paragraph()
        p.text = line
        p.font.name = FONT
        p.font.size = Pt(size)
        p.font.color.rgb = color
        p.space_after = Pt(gap)
        p.level = 0
    return box


def connector(slide, x1, y1, x2, y2, color=LINE, width=1.5, arrow=True):
    line = slide.shapes.add_connector(
        MSO_CONNECTOR.STRAIGHT, inch(x1), inch(y1), inch(x2), inch(y2)
    )
    line.line.color.rgb = color
    line.line.width = Pt(width)
    if arrow:
        line.line.end_arrowhead = True
    return line


def pill(slide, x, y, w, label, fill=PANEL2, color=MUTED):
    shape(slide, x, y, w, 0.32, fill)
    text(slide, x + 0.08, y + 0.015, w - 0.16, 0.26, label, 9, color, True,
         align=PP_ALIGN.CENTER, valign=MSO_ANCHOR.MIDDLE)


def new_slide(prs, section, title, subtitle=None):
    slide = prs.slides.add_slide(prs.slide_layouts[6])
    set_background(slide)
    text(slide, 0.62, 0.34, 3.4, 0.28, section.upper(), 9, ORANGE, True)
    text(slide, 0.62, 0.72, 12.0, 0.54, title, 26, WHITE, True, font=FONT_HEAD)
    if subtitle:
        text(slide, 0.64, 1.33, 12.0, 0.38, subtitle, 12, MUTED)
    rect = shape(slide, 0.62, 7.12, 12.08, 0.012, LINE, radius=False)
    text(slide, 0.65, 7.18, 8.5, 0.18, "JOBPULSE  /  TECHNICAL TEAM BRIEFING  /  30 NOV 2026",
         7.5, FAINT, True)
    text(slide, 12.03, 7.16, 0.55, 0.22, f"{len(prs.slides):02d}", 8, MUTED,
         align=PP_ALIGN.RIGHT)
    return slide


def bullet_card(slide, x, y, w, h, title, body, accent=ORANGE, tag=None):
    shape(slide, x, y, w, h, PANEL, line_color=LINE)
    shape(slide, x, y, 0.055, h, accent, radius=False)
    if tag:
        pill(slide, x + 0.22, y + 0.18, min(1.45, w - 0.44), tag, PANEL2, accent)
        title_y = y + 0.61
    else:
        title_y = y + 0.24
    text(slide, x + 0.22, title_y, w - 0.44, 0.4, title, 15, WHITE, True)
    text(slide, x + 0.22, title_y + 0.48, w - 0.44, h - (title_y - y) - 0.6,
         body, 11.5, MUTED)


def add_title_slide(prs):
    slide = prs.slides.add_slide(prs.slide_layouts[6])
    set_background(slide)
    shape(slide, 8.35, -0.75, 6.1, 6.1, NAVY2)
    shape(slide, 9.45, 0.35, 3.9, 3.9, PANEL)
    shape(slide, 10.36, 1.26, 2.08, 2.08, ORANGE)
    text(slide, 10.36, 1.78, 2.08, 0.65, "JP", 32, WHITE, True,
         align=PP_ALIGN.CENTER, valign=MSO_ANCHOR.MIDDLE, font=FONT_HEAD)
    text(slide, 0.82, 0.7, 3.2, 0.34, "MORINGA SCHOOL  ·  DSF-FT16", 10, MUTED, True)
    text(slide, 0.82, 1.65, 7.6, 0.9, "JobPulse", 48, WHITE, True, font=FONT_HEAD)
    shape(slide, 0.84, 2.68, 1.12, 0.06, ORANGE, radius=False)
    text(slide, 0.82, 3.05, 7.35, 1.22,
         "African tech job-market intelligence\nand career support", 25, WHITE, True, font=FONT_HEAD)
    text(slide, 0.85, 4.65, 6.85, 0.8,
         "A technical walkthrough of the data pipeline, product, AI components, "
         "and production operations.", 14, MUTED)
    pill(slide, 0.85, 6.27, 2.18, "ENGINEERING BRIEFING", PANEL2, TEAL)
    text(slide, 0.85, 6.78, 5.5, 0.25, "30 NOVEMBER 2026", 9, FAINT, True)
    return slide


def add_problem_slide(prs):
    slide = new_slide(prs, "01 · Context", "The market is fragmented. JobPulse makes it legible.",
                      "One platform connects market signals with practical candidate workflows.")
    bullet_card(slide, 0.65, 2.0, 3.85, 2.7, "Scattered listings",
                "Jobs are spread across boards, countries, and incompatible formats. "
                "A common view is difficult to build.", BLUE, "MARKET")
    bullet_card(slide, 4.74, 2.0, 3.85, 2.7, "Unclear demand",
                "Candidates often lack a current, evidence-based picture of which "
                "skills and roles appear in postings.", TEAL, "SIGNALS")
    bullet_card(slide, 8.83, 2.0, 3.85, 2.7, "Disconnected tools",
                "Job discovery, CV feedback, and learning resources are often "
                "separate experiences.", GOLD, "JOURNEY")
    shape(slide, 0.65, 5.03, 12.03, 1.18, NAVY2, line_color=LINE)
    text(slide, 0.96, 5.29, 11.35, 0.56,
         "JobPulse collects  →  normalizes  →  analyzes  →  serves insights and candidate tools",
         18, WHITE, True, align=PP_ALIGN.CENTER, valign=MSO_ANCHOR.MIDDLE)
    text(slide, 0.8, 6.48, 11.7, 0.3,
         "Decision support, not a hiring decision or a guarantee that a listing is still open.",
         10, MUTED, align=PP_ALIGN.CENTER)
    return slide


def add_product_slide(prs):
    slide = new_slide(prs, "02 · Product", "Two connected views of the same job market",
                      "A shared data layer powers both market intelligence and candidate-facing features.")
    shape(slide, 0.7, 2.0, 5.82, 3.85, PANEL, line_color=LINE)
    shape(slide, 6.8, 2.0, 5.82, 3.85, PANEL, line_color=LINE)
    pill(slide, 1.02, 2.27, 1.46, "MARKET VIEW", NAVY2, BLUE)
    pill(slide, 7.12, 2.27, 1.72, "CANDIDATE VIEW", NAVY2, TEAL)
    text(slide, 1.02, 2.85, 5.0, 0.52, "What is changing in the market?", 19, WHITE, True)
    rich_lines(slide, 1.05, 3.57, 4.95, 1.85, [
        "• Skills demand and country breakdowns",
        "• Remote-work and career-path insights",
        "• Searchable job listings and source links",
    ], 13, MUTED, 12)
    text(slide, 7.12, 2.85, 5.0, 0.52, "How can I act on those signals?", 19, WHITE, True)
    rich_lines(slide, 7.15, 3.57, 4.95, 1.85, [
        "• CV extraction and explainable skill gaps",
        "• Weighted job matching and resources",
        "• Grounded assistant with retrieved evidence",
    ], 13, MUTED, 12)
    connector(slide, 6.52, 3.94, 6.8, 3.94, ORANGE, 2)
    text(slide, 0.92, 6.18, 11.6, 0.32,
         "The platform reuses one normalized job dataset; outputs remain tied to data quality and freshness.",
         11, MUTED, align=PP_ALIGN.CENTER)
    return slide


def add_architecture_slide(prs):
    slide = new_slide(prs, "03 · Architecture", "One pipeline; a separate serving system",
                      "The data runner builds artifacts. The backend serves requests and maintains its own database.")
    group_y, group_h = 2.0, 3.85
    groups = [
        (0.62, 2.18, "01  SOURCES", BLUE),
        (3.02, 5.35, "02  DATA PIPELINE", TEAL),
        (8.68, 4.02, "03  PRODUCT", GOLD),
    ]
    for x, w, label, color in groups:
        shape(slide, x, group_y, w, group_h, NAVY2, line_color=LINE)
        pill(slide, x + 0.2, group_y + 0.2, min(1.8, w - 0.4), label, PANEL, color)

    source_nodes = [
        ("Job boards", 0.95, 2.85),
        ("TechMap", 0.95, 3.63),
        ("Public data", 0.95, 4.41),
    ]
    for label, x, y in source_nodes:
        shape(slide, x, y, 1.55, 0.48, PANEL)
        text(slide, x + 0.06, y + 0.06, 1.43, 0.34, label, 11, WHITE, True,
             align=PP_ALIGN.CENTER, valign=MSO_ANCHOR.MIDDLE)

    pipeline_nodes = [
        ("Collect + merge", 3.36, 2.88, 1.48),
        ("Validate + clean", 5.04, 2.88, 1.48),
        ("NLP + analytics", 6.72, 2.88, 1.42),
        ("RAG index", 5.05, 4.25, 1.48),
    ]
    for label, x, y, w in pipeline_nodes:
        shape(slide, x, y, w, 0.66, PANEL)
        text(slide, x + 0.08, y + 0.08, w - 0.16, 0.48, label, 10.5, WHITE, True,
             align=PP_ALIGN.CENTER, valign=MSO_ANCHOR.MIDDLE)
    connector(slide, 4.84, 3.21, 5.04, 3.21, TEAL)
    connector(slide, 6.52, 3.21, 6.72, 3.21, TEAL)
    connector(slide, 7.42, 3.54, 6.22, 4.25, TEAL)
    text(slide, 3.42, 5.12, 4.62, 0.43,
         "Outputs: CSV / Parquet · analytics · vectors + metadata", 10, MUTED,
         align=PP_ALIGN.CENTER)

    product_nodes = [
        ("React app", 8.99, 2.88, 1.5),
        ("FastAPI", 10.76, 2.88, 1.5),
        ("PostgreSQL", 8.99, 4.25, 1.5),
        ("Ollama", 10.76, 4.25, 1.5),
    ]
    for label, x, y, w in product_nodes:
        shape(slide, x, y, w, 0.66, PANEL)
        text(slide, x + 0.07, y + 0.08, w - 0.14, 0.48, label, 11, WHITE, True,
             align=PP_ALIGN.CENTER, valign=MSO_ANCHOR.MIDDLE)
    connector(slide, 10.49, 3.21, 10.76, 3.21, GOLD)
    connector(slide, 11.5, 3.54, 9.74, 4.25, GOLD)
    connector(slide, 11.5, 3.54, 11.5, 4.25, GOLD)
    connector(slide, 8.37, 4.58, 8.99, 4.58, ORANGE, 1.7)
    text(slide, 0.8, 6.2, 11.8, 0.34,
         "Important boundary: rebuilding local artifacts does not automatically refresh a populated production database.",
         11, PALE_ORANGE, True, align=PP_ALIGN.CENTER)
    return slide


def add_pipeline_slide(prs):
    slide = new_slide(prs, "04 · Data engineering", "From source pages to reusable market signals",
                      "The pipeline standardizes heterogeneous postings before analytics and retrieval.")
    steps = [
        ("01", "Collect", "15 registered\nsource collectors", BLUE),
        ("02", "Normalize", "22-field record\ncontract + IDs", TEAL),
        ("03", "Clean", "Deduplicate and\nstandardize fields", GOLD),
        ("04", "Enrich", "Skills + role\nmetadata extraction", ORANGE),
        ("05", "Publish", "Analytics, job data\nand RAG index", GREEN),
    ]
    start_x, width, gap = 0.66, 2.22, 0.24
    for i, (num, title, desc, color) in enumerate(steps):
        x = start_x + i * (width + gap)
        shape(slide, x, 2.3, width, 2.32, PANEL, line_color=LINE)
        pill(slide, x + 0.18, 2.51, 0.54, num, NAVY2, color)
        text(slide, x + 0.18, 3.12, width - 0.36, 0.38, title, 16, WHITE, True)
        text(slide, x + 0.18, 3.68, width - 0.36, 0.74, desc, 11.5, MUTED)
        if i < len(steps) - 1:
            connector(slide, x + width, 3.46, x + width + gap, 3.46, color, 1.7)
    shape(slide, 0.66, 5.12, 12.06, 1.0, NAVY2, line_color=LINE)
    text(slide, 0.95, 5.32, 2.2, 0.25, "DATA QUALITY REALITY", 9, ORANGE, True)
    text(slide, 0.95, 5.64, 11.2, 0.32,
         "Posting dates, salary, work mode, and source availability are uneven; analytics describe collected data, not a perfect census.",
         11, MUTED)
    text(slide, 0.82, 6.42, 11.7, 0.27,
         "Stable IDs and deduplication make repeated collection manageable; source-level freshness still needs monitoring.",
         10, MUTED, align=PP_ALIGN.CENTER)
    return slide


def add_user_journey_slide(prs):
    slide = new_slide(prs, "05 · Application", "The user experience is built around actionable steps",
                      "The React frontend calls a FastAPI service; account-specific CV data is protected by authentication.")
    journey = [
        ("1", "Explore", "Market snapshot,\nskills and roles", BLUE),
        ("2", "Sign in", "Google identity\nand JWT session", TEAL),
        ("3", "Analyze", "Upload PDF/DOCX;\nextract CV signals", ORANGE),
        ("4", "Act", "Review gaps, matches\nand resources", GOLD),
    ]
    for i, (num, title, desc, color) in enumerate(journey):
        x = 0.78 + i * 3.13
        shape(slide, x, 2.37, 2.63, 2.45, PANEL, line_color=LINE)
        shape(slide, x + 0.22, 2.62, 0.44, 0.44, color)
        text(slide, x + 0.22, 2.67, 0.44, 0.31, num, 12, NAVY, True,
             align=PP_ALIGN.CENTER, valign=MSO_ANCHOR.MIDDLE)
        text(slide, x + 0.22, 3.32, 2.16, 0.38, title, 17, WHITE, True)
        text(slide, x + 0.22, 3.91, 2.16, 0.64, desc, 11.5, MUTED)
        if i < len(journey) - 1:
            connector(slide, x + 2.63, 3.61, x + 3.13, 3.61, color, 1.8)
    bullet_card(slide, 0.78, 5.05, 5.75, 1.34, "Transparent score",
                "CV score is a documented deterministic composite—not a model prediction.", ORANGE)
    bullet_card(slide, 6.8, 5.05, 5.75, 1.34, "Deterministic matching",
                "Job ranking weights skills, experience, and location; it is not trained ranking.", TEAL)
    return slide


def add_rag_slide(prs):
    slide = new_slide(prs, "06 · AI assistant", "Ground answers in jobs and database aggregates",
                      "Retrieval and SQL provide evidence; the language model helps compose a response.")
    nodes = [
        (0.72, "Question", "Query + recent\nclient context", BLUE),
        (3.05, "Evidence", "Relevant jobs +\nmarket aggregates", TEAL),
        (5.82, "Generator", "Ollama model\n(default Qwen 0.5B)", ORANGE),
        (8.59, "Response", "Answer + sources;\nSSE streaming", GOLD),
    ]
    for x, title, desc, color in nodes:
        shape(slide, x, 2.38, 2.03, 1.72, PANEL, line_color=LINE)
        pill(slide, x + 0.16, 2.58, 1.7, title.upper(), NAVY2, color)
        text(slide, x + 0.16, 3.1, 1.7, 0.66, desc, 11, WHITE, True,
             align=PP_ALIGN.CENTER, valign=MSO_ANCHOR.MIDDLE)
    for x1, x2, color in [(2.75, 3.05, BLUE), (5.08, 5.82, TEAL), (7.85, 8.59, ORANGE)]:
        connector(slide, x1, 3.23, x2, 3.23, color, 1.8)

    shape(slide, 10.95, 2.38, 1.62, 1.72, NAVY2, line_color=LINE)
    pill(slide, 11.1, 2.58, 1.32, "FALLBACK", PANEL, GREEN)
    text(slide, 11.1, 3.1, 1.3, 0.66, "DB or grounded\ntemplate", 10, WHITE, True,
         align=PP_ALIGN.CENTER, valign=MSO_ANCHOR.MIDDLE)
    connector(slide, 10.62, 3.23, 10.95, 3.23, GOLD, 1.8)

    bullet_card(slide, 0.75, 4.75, 3.75, 1.42, "Semantic index",
                "14,830 vectors · 384 dimensions. ONNX is used in slim images; TF-IDF is the fallback.", BLUE)
    bullet_card(slide, 4.78, 4.75, 3.75, 1.42, "Evidence, not certainty",
                "The assistant can still miss context or generate unsupported details. Source review matters.", ORANGE)
    bullet_card(slide, 8.81, 4.75, 3.75, 1.42, "No shared chat store",
                "Recent turns are sent by the client; the API does not keep cross-user conversation history.", TEAL)
    return slide


def add_data_slide(prs):
    slide = new_slide(prs, "07 · Data snapshot", "Three counts. Three different purposes.",
                      "Repository snapshot committed to master on 30 November 2026; these are not live service counts.")
    metrics = [
        ("26,391", "rows", "Complete processed master\n(master_full.csv)", BLUE),
        ("18,140", "rows", "Africa master dataset\n(external master CSV)", TEAL),
        ("14,830", "vectors", "RAG searchable records\n(384-d float32 index)", ORANGE),
    ]
    for i, (value, unit, label, color) in enumerate(metrics):
        x = 0.75 + i * 4.08
        shape(slide, x, 2.28, 3.73, 2.25, PANEL, line_color=LINE)
        text(slide, x + 0.24, 2.62, 3.25, 0.66, value, 31, color, True, font=FONT_HEAD)
        text(slide, x + 0.26, 3.3, 3.18, 0.25, unit.upper(), 9, MUTED, True)
        text(slide, x + 0.26, 3.73, 3.18, 0.56, label, 11.5, WHITE)
    shape(slide, 0.75, 4.93, 11.88, 1.16, NAVY2, line_color=LINE)
    text(slide, 1.03, 5.17, 11.3, 0.58,
         "A committed dataset or index is a build input. A populated production database is refreshed separately.",
         14, PALE_ORANGE, True, align=PP_ALIGN.CENTER, valign=MSO_ANCHOR.MIDDLE)
    text(slide, 0.88, 6.39, 11.6, 0.24,
         "RAG index coverage is smaller than the full CSV; data pipelines and backend ingestion are separate refresh paths.",
         10, MUTED, align=PP_ALIGN.CENTER)
    return slide


def add_deployment_slide(prs):
    slide = new_slide(prs, "08 · Operations", "Code deployment is not the same as data refresh",
                      "A production database persists across image releases and intentionally skips ingestion when already populated.")
    lanes = [
        (0.72, "CODE + ARTIFACTS", [
            "Merge to master",
            "Build backend image",
            "Ship CSV / RAG index",
        ], BLUE),
        (4.72, "DATABASE REFRESH", [
            "Temporarily enable FORCE_REINGEST",
            "Redeploy; verify Auto-ingest complete",
            "Unset flag and redeploy",
        ], ORANGE),
        (8.72, "VERIFY", [
            "Check logs and health endpoints",
            "Compare live job count to snapshot",
            "Confirm next startup skips re-ingest",
        ], TEAL),
    ]
    for x, title, items, color in lanes:
        shape(slide, x, 2.2, 3.78, 3.28, PANEL, line_color=LINE)
        pill(slide, x + 0.22, 2.42, 2.0, title, NAVY2, color)
        for i, item in enumerate(items):
            yy = 3.05 + i * 0.72
            shape(slide, x + 0.23, yy + 0.02, 0.23, 0.23, color)
            text(slide, x + 0.27, yy + 0.005, 0.16, 0.24, str(i + 1), 8, NAVY, True,
                 align=PP_ALIGN.CENTER, valign=MSO_ANCHOR.MIDDLE)
            text(slide, x + 0.59, yy - 0.02, 2.9, 0.5, item, 10.5, WHITE, i == 0)
    connector(slide, 4.5, 3.82, 4.72, 3.82, BLUE, 1.8)
    connector(slide, 8.5, 3.82, 8.72, 3.82, ORANGE, 1.8)
    shape(slide, 0.72, 5.83, 11.78, 0.65, NAVY2, line_color=LINE)
    text(slide, 0.95, 5.99, 11.32, 0.3,
         "If FORCE_REINGEST remains enabled, every restart may repeat a costly full refresh.",
         12, PALE_ORANGE, True, align=PP_ALIGN.CENTER)
    return slide


def add_security_slide(prs):
    slide = new_slide(prs, "09 · Trust & quality", "Trust depends on clear boundaries and honest claims",
                      "The product combines personal data, scraped listings, deterministic rules, and generated language.")
    bullet_card(slide, 0.72, 2.0, 3.78, 1.65, "Candidate privacy",
                "Authenticated CV ownership checks; use private durable object storage in production.", TEAL)
    bullet_card(slide, 4.78, 2.0, 3.78, 1.65, "Data quality",
                "Dates, salaries, work modes, and source coverage are incomplete or uneven.", GOLD)
    bullet_card(slide, 8.84, 2.0, 3.78, 1.65, "Model transparency",
                "CV score and recommender are rule-based; optional classifier/model availability is reported.", BLUE)
    bullet_card(slide, 0.72, 4.02, 3.78, 1.65, "Assistant safeguards",
                "Evidence-grounding, source links, and database/template fallbacks reduce—but don't remove—errors.", ORANGE)
    bullet_card(slide, 4.78, 4.02, 3.78, 1.65, "Operational risk",
                "Scrapers can be blocked; backend cold starts and model warm-ups can delay first requests.", RED)
    bullet_card(slide, 8.84, 4.02, 3.78, 1.65, "Production hardening",
                "Manage schema migrations, secret rotation, backup/restore, retention, and freshness alerts.", TEAL)
    return slide


def add_evaluation_slide(prs):
    slide = new_slide(prs, "10 · Evaluation", "We kept the baseline after a small model comparison",
                      "Same evidence and retrieval; eight questions. Useful directional signal, not a comprehensive evaluation.")
    shape(slide, 0.78, 2.18, 7.15, 3.65, PANEL, line_color=LINE)
    text(slide, 1.05, 2.47, 6.45, 0.38, "Expected-fact coverage", 16, WHITE, True)
    # Simple labeled bar chart, intentionally not dependent on external chart assets.
    chart_x, chart_w = 3.0, 4.15
    text(slide, 1.08, 3.19, 1.7, 0.34, "Base RAG", 12, WHITE, True)
    shape(slide, chart_x, 3.19, chart_w * 0.815, 0.42, BLUE)
    text(slide, chart_x + chart_w * 0.815 + 0.12, 3.18, 0.7, 0.35, "81.5%", 11, WHITE, True)
    text(slide, 1.08, 4.04, 1.7, 0.34, "Fine-tuned", 12, WHITE, True)
    shape(slide, chart_x, 4.04, chart_w * 0.778, 0.42, ORANGE)
    text(slide, chart_x + chart_w * 0.778 + 0.12, 4.03, 0.7, 0.35, "77.8%", 11, WHITE, True)
    text(slide, 1.08, 4.93, 6.5, 0.52,
         "Hallucination proxy: base 0% · fine-tuned 50%\nMedian latency: 2.77s · 6.88s",
         11, MUTED)
    shape(slide, 8.25, 2.18, 4.28, 3.65, NAVY2, line_color=LINE)
    pill(slide, 8.55, 2.47, 1.55, "WHAT IT SAYS", PANEL, TEAL)
    text(slide, 8.55, 3.05, 3.65, 1.25,
         "The fine-tuned option did not outperform the baseline in this run, so it is not the default.",
         14, WHITE, True)
    text(slide, 8.55, 4.55, 3.55, 0.87,
         "Small sample, heuristic scoring, and model quantization differences limit the conclusion.",
         10.5, MUTED)
    text(slide, 0.9, 6.22, 11.6, 0.34,
         "Next: larger reviewed test set; source correctness, fact coverage, unsupported claims, and latency.",
         11, PALE_ORANGE, True, align=PP_ALIGN.CENTER)
    return slide


def add_roadmap_slide(prs):
    slide = new_slide(prs, "11 · Discussion", "What we should improve next",
                      "The most valuable next step is observability across the data-to-database boundary.")
    priorities = [
        ("01", "Freshness visibility", "Expose pipeline run, source success, index build, and DB ingestion timestamps.", ORANGE),
        ("02", "Repeatable refresh", "One verified process from collection to live DB count; always unset the force flag.", TEAL),
        ("03", "Better evaluation", "Human-reviewed RAG cases and measurable answer/source quality.", BLUE),
        ("04", "Production resilience", "Durable CV workers, migrations, backup/restore, and alerting.", GOLD),
    ]
    for i, (num, title, desc, color) in enumerate(priorities):
        y = 2.0 + i * 1.08
        shape(slide, 0.82, y, 11.7, 0.82, PANEL, line_color=LINE)
        pill(slide, 1.04, y + 0.22, 0.62, num, NAVY2, color)
        text(slide, 1.92, y + 0.14, 2.8, 0.33, title, 14, WHITE, True)
        text(slide, 4.7, y + 0.14, 7.35, 0.48, desc, 11, MUTED)
    shape(slide, 0.82, 6.48, 11.7, 0.42, ORANGE)
    text(slide, 1.02, 6.52, 11.3, 0.29,
         "Questions  ·  Which market signals matter most?  ·  What should we measure next?",
         11, WHITE, True, align=PP_ALIGN.CENTER, valign=MSO_ANCHOR.MIDDLE)
    return slide


def add_qa_slide(prs):
    slide = new_slide(prs, "Appendix · Q&A", "Questions the team is likely to ask",
                      "Short answers keep the discussion accurate and avoid overstating model or deployment behavior.")
    qa = [
        ("Are listings verified live?", "No. Users should confirm status at the source."),
        ("Is the CV score AI?", "No—it's a deterministic composite of extracted signals."),
        ("Is the recommender trained?", "No—it's weighted matching across skills, experience, and location."),
        ("Did production get the new data?", "Only after DB refresh is verified; a committed file isn't enough."),
        ("Can the assistant hallucinate?", "Yes. Evidence and fallbacks reduce risk but don't eliminate it."),
        ("Is scheduled ingestion active?", "Only if secrets are configured and workflow runs succeed."),
    ]
    for i, (question, answer) in enumerate(qa):
        col, row = i % 2, i // 2
        x = 0.78 + col * 6.07
        y = 2.0 + row * 1.38
        shape(slide, x, y, 5.78, 1.13, PANEL, line_color=LINE)
        text(slide, x + 0.2, y + 0.15, 5.35, 0.33, question, 12.5, WHITE, True)
        text(slide, x + 0.2, y + 0.58, 5.35, 0.4, answer, 10.5, MUTED)
    return slide


def build_deck(output: Path) -> None:
    prs = Presentation()
    prs.slide_width = inch(SW)
    prs.slide_height = inch(SH)
    prs.core_properties.title = "JobPulse Technical Team Briefing"
    prs.core_properties.subject = "Project architecture, data, AI, and operations"
    prs.core_properties.author = "JobPulse"
    prs.core_properties.keywords = "JobPulse, technical presentation, RAG, data engineering"

    add_title_slide(prs)
    add_problem_slide(prs)
    add_product_slide(prs)
    add_architecture_slide(prs)
    add_pipeline_slide(prs)
    add_user_journey_slide(prs)
    add_rag_slide(prs)
    add_data_slide(prs)
    add_deployment_slide(prs)
    add_security_slide(prs)
    add_evaluation_slide(prs)
    add_roadmap_slide(prs)
    add_qa_slide(prs)

    output.parent.mkdir(parents=True, exist_ok=True)
    prs.save(output)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, default=DEFAULT_OUTPUT)
    args = parser.parse_args()
    build_deck(args.output.resolve())
    print(f"Created {args.output.resolve()}")


if __name__ == "__main__":
    main()
