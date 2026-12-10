from __future__ import annotations

from datetime import date
from pathlib import Path

from docx import Document
from docx.enum.section import WD_ORIENT, WD_SECTION
from docx.enum.table import WD_TABLE_ALIGNMENT
from docx.enum.text import WD_ALIGN_PARAGRAPH, WD_BREAK
from docx.oxml import OxmlElement
from docx.oxml.ns import qn
from docx.shared import Inches, Pt, RGBColor

ROOT = Path(__file__).resolve().parents[2]
FIG = Path(__file__).resolve().parent
OUT = ROOT / "7Rs_Technical_Architecture.docx"

NAVY = RGBColor(0x0F, 0x17, 0x2A)
BLUE = RGBColor(0x1D, 0x4E, 0xD8)
SLATE = RGBColor(0x33, 0x41, 0x55)
MUTED = RGBColor(0x64, 0x74, 0x8B)
WHITE = RGBColor(0xFF, 0xFF, 0xFF)


def shade_paragraph(paragraph, fill: str) -> None:
    p_pr = paragraph._p.get_or_add_pPr()
    shd = OxmlElement("w:shd")
    shd.set(qn("w:val"), "clear")
    shd.set(qn("w:color"), "auto")
    shd.set(qn("w:fill"), fill)
    p_pr.insert_element_before(
        shd, "w:tabs", "w:suppressAutoHyphens", "w:kinsoku", "w:wordWrap",
        "w:overflowPunct", "w:topLinePunct", "w:autoSpaceDE", "w:autoSpaceDN",
        "w:bidi", "w:adjustRightInd", "w:snapToGrid", "w:spacing", "w:ind",
        "w:contextualSpacing", "w:mirrorIndents", "w:suppressOverlap", "w:jc",
        "w:textDirection", "w:textAlignment", "w:textboxTightWrap", "w:outlineLvl",
        "w:divId", "w:cnfStyle", "w:rPr", "w:sectPr", "w:pPrChange",
    )


def border_paragraph(paragraph, color: str = "CBD5E1") -> None:
    p_pr = paragraph._p.get_or_add_pPr()
    borders = OxmlElement("w:pBdr")
    for edge in ("top", "left", "bottom", "right"):
        element = OxmlElement(f"w:{edge}")
        element.set(qn("w:val"), "single")
        element.set(qn("w:sz"), "4")
        element.set(qn("w:space"), "4")
        element.set(qn("w:color"), color)
        borders.append(element)
    p_pr.insert_element_before(
        borders, "w:shd", "w:tabs", "w:suppressAutoHyphens", "w:kinsoku", "w:wordWrap",
        "w:overflowPunct", "w:topLinePunct", "w:autoSpaceDE", "w:autoSpaceDN",
        "w:bidi", "w:adjustRightInd", "w:snapToGrid", "w:spacing", "w:ind",
        "w:contextualSpacing", "w:mirrorIndents", "w:suppressOverlap", "w:jc",
        "w:textDirection", "w:textAlignment", "w:textboxTightWrap", "w:outlineLvl",
        "w:divId", "w:cnfStyle", "w:rPr", "w:sectPr", "w:pPrChange",
    )


def shade_cell(cell, fill: str) -> None:
    tc_pr = cell._tc.get_or_add_tcPr()
    shd = OxmlElement("w:shd")
    shd.set(qn("w:val"), "clear")
    shd.set(qn("w:color"), "auto")
    shd.set(qn("w:fill"), fill)
    tc_pr.insert_element_before(
        shd, "w:noWrap", "w:tcMar", "w:textDirection", "w:tcFitText", "w:vAlign",
        "w:hideMark", "w:headers", "w:cellIns", "w:cellDel", "w:cellMerge", "w:tcPrChange",
    )


def add_code(doc: Document, text: str, size: float = 8.0) -> None:
    paragraph = doc.add_paragraph()
    paragraph.paragraph_format.space_before = Pt(3)
    paragraph.paragraph_format.space_after = Pt(8)
    paragraph.paragraph_format.left_indent = Inches(0.10)
    paragraph.paragraph_format.right_indent = Inches(0.05)
    run = paragraph.add_run(text.rstrip())
    run.font.name = "Consolas"
    run._element.rPr.rFonts.set(qn("w:eastAsia"), "Consolas")
    run.font.size = Pt(size)
    run.font.color.rgb = NAVY
    shade_paragraph(paragraph, "F8FAFC")
    border_paragraph(paragraph)


def add_callout(doc: Document, title: str, text: str, fill: str = "EFF6FF", border: str = "BFDBFE") -> None:
    paragraph = doc.add_paragraph()
    paragraph.paragraph_format.space_before = Pt(6)
    paragraph.paragraph_format.space_after = Pt(10)
    paragraph.paragraph_format.left_indent = Inches(0.10)
    lead = paragraph.add_run(title + " ")
    lead.bold = True
    lead.font.color.rgb = BLUE
    paragraph.add_run(text)
    shade_paragraph(paragraph, fill)
    border_paragraph(paragraph, border)


def add_bullets(doc: Document, items: list[str]) -> None:
    for item in items:
        paragraph = doc.add_paragraph(style="List Bullet")
        paragraph.paragraph_format.space_after = Pt(2)
        if "|" in item:
            lead, rest = item.split("|", 1)
            run = paragraph.add_run(lead.strip() + " ")
            run.bold = True
            paragraph.add_run(rest.strip())
        else:
            paragraph.add_run(item)


def add_numbered(doc: Document, items: list[str]) -> None:
    for index, item in enumerate(items, start=1):
        paragraph = doc.add_paragraph()
        paragraph.paragraph_format.left_indent = Inches(0.25)
        paragraph.paragraph_format.first_line_indent = Inches(-0.2)
        paragraph.paragraph_format.space_after = Pt(2)
        number = paragraph.add_run(f"{index}. ")
        number.bold = True
        number.font.color.rgb = BLUE
        if "|" in item:
            lead, rest = item.split("|", 1)
            run = paragraph.add_run(lead.strip() + " ")
            run.bold = True
            paragraph.add_run(rest.strip())
        else:
            paragraph.add_run(item)


def add_table(
    doc: Document,
    headers: list[str],
    rows: list[list[str]],
    widths: list[float] | None = None,
    font_size: float = 8.5,
) -> None:
    table = doc.add_table(rows=1, cols=len(headers))
    table.style = "Table Grid"
    table.alignment = WD_TABLE_ALIGNMENT.CENTER
    table.autofit = False

    header_row = table.rows[0]
    header_props = header_row._tr.get_or_add_trPr()
    cant_split = OxmlElement("w:cantSplit")
    cant_split.set(qn("w:val"), "true")
    header_props.append(cant_split)
    repeat = OxmlElement("w:tblHeader")
    repeat.set(qn("w:val"), "true")
    header_props.append(repeat)

    header_cells = header_row.cells
    for index, header in enumerate(headers):
        header_cells[index].text = header
        shade_cell(header_cells[index], "0F172A")
        for paragraph in header_cells[index].paragraphs:
            for run in paragraph.runs:
                run.bold = True
                run.font.size = Pt(font_size)
                run.font.color.rgb = WHITE
        if widths:
            header_cells[index].width = Inches(widths[index])

    for row_index, row in enumerate(rows):
        table_row = table.add_row()
        row_props = table_row._tr.get_or_add_trPr()
        no_split = OxmlElement("w:cantSplit")
        no_split.set(qn("w:val"), "true")
        row_props.append(no_split)
        cells = table_row.cells
        for column_index, value in enumerate(row):
            cells[column_index].text = str(value)
            for paragraph in cells[column_index].paragraphs:
                paragraph.paragraph_format.space_after = Pt(0)
                for run in paragraph.runs:
                    run.font.size = Pt(font_size)
            if row_index % 2 == 1:
                shade_cell(cells[column_index], "F8FAFC")
            if widths:
                cells[column_index].width = Inches(widths[column_index])

    spacer = doc.add_paragraph()
    spacer.paragraph_format.space_after = Pt(2)


def add_page_field(paragraph, field: str) -> None:
    run = paragraph.add_run()
    begin = OxmlElement("w:fldChar")
    begin.set(qn("w:fldCharType"), "begin")
    instruction = OxmlElement("w:instrText")
    instruction.set(qn("xml:space"), "preserve")
    instruction.text = field
    separate = OxmlElement("w:fldChar")
    separate.set(qn("w:fldCharType"), "separate")
    text = OxmlElement("w:t")
    text.text = "1"
    end = OxmlElement("w:fldChar")
    end.set(qn("w:fldCharType"), "end")
    run._r.append(begin)
    run._r.append(instruction)
    run._r.append(separate)
    run._r.append(text)
    run._r.append(end)
    run.font.size = Pt(8)
    run.font.color.rgb = MUTED


def add_figure(doc: Document, filename: str, caption: str, note: str = "") -> None:
    """Place a figure on its own landscape page, then return to portrait flow."""

    landscape = doc.add_section(WD_SECTION.NEW_PAGE)
    landscape.orientation = WD_ORIENT.LANDSCAPE
    landscape.page_width = Inches(11)
    landscape.page_height = Inches(8.5)
    landscape.top_margin = Inches(0.5)
    landscape.bottom_margin = Inches(0.45)
    landscape.left_margin = Inches(0.5)
    landscape.right_margin = Inches(0.5)

    doc.add_picture(str(FIG / filename), width=Inches(9.8))
    doc.paragraphs[-1].alignment = WD_ALIGN_PARAGRAPH.CENTER
    doc.paragraphs[-1].paragraph_format.space_before = Pt(6)
    doc.paragraphs[-1].paragraph_format.space_after = Pt(4)

    caption_paragraph = doc.add_paragraph()
    caption_paragraph.alignment = WD_ALIGN_PARAGRAPH.CENTER
    caption_paragraph.paragraph_format.space_after = Pt(4)
    caption_run = caption_paragraph.add_run(caption)
    caption_run.italic = True
    caption_run.font.size = Pt(9)
    caption_run.font.color.rgb = MUTED

    if note:
        note_paragraph = doc.add_paragraph()
        note_paragraph.alignment = WD_ALIGN_PARAGRAPH.CENTER
        note_paragraph.paragraph_format.space_after = Pt(0)
        lead = note_paragraph.add_run("What to notice  ")
        lead.bold = True
        lead.font.size = Pt(8.5)
        lead.font.color.rgb = BLUE
        rest = note_paragraph.add_run(note)
        rest.font.size = Pt(8.5)
        rest.font.color.rgb = SLATE

    portrait = doc.add_section(WD_SECTION.NEW_PAGE)
    portrait.orientation = WD_ORIENT.PORTRAIT
    portrait.page_width = Inches(8.5)
    portrait.page_height = Inches(11)
    portrait.top_margin = Inches(0.7)
    portrait.bottom_margin = Inches(0.65)
    portrait.left_margin = Inches(0.75)
    portrait.right_margin = Inches(0.75)


doc = Document()
section = doc.sections[0]
section.top_margin = Inches(0.7)
section.bottom_margin = Inches(0.65)
section.left_margin = Inches(0.75)
section.right_margin = Inches(0.75)

normal = doc.styles["Normal"]
normal.font.name = "Calibri"
normal.font.size = Pt(10.5)
normal.font.color.rgb = SLATE
normal.paragraph_format.space_after = Pt(5)
normal.paragraph_format.line_spacing = 1.08

for name, size, color, before in (
    ("Heading 1", 15, NAVY, 14),
    ("Heading 2", 11.5, BLUE, 10),
    ("Heading 3", 10.5, SLATE, 8),
):
    style = doc.styles[name]
    style.font.name = "Calibri"
    style.font.size = Pt(size)
    style.font.bold = True
    style.font.color.rgb = color
    style.paragraph_format.space_before = Pt(before)
    style.paragraph_format.space_after = Pt(4)
    style.paragraph_format.keep_with_next = True

footer = section.footer
footer_paragraph = footer.paragraphs[0]
footer_paragraph.alignment = WD_ALIGN_PARAGRAPH.CENTER
footer_run = footer_paragraph.add_run("7 Rs Migration Platform  ·  Technical Architecture  ·  Page ")
footer_run.font.size = Pt(8)
footer_run.font.color.rgb = MUTED
add_page_field(footer_paragraph, "PAGE")
of_run = footer_paragraph.add_run(" of ")
of_run.font.size = Pt(8)
of_run.font.color.rgb = MUTED
add_page_field(footer_paragraph, "NUMPAGES")

# --------------------------------------------------------------------------- #
# Cover
# --------------------------------------------------------------------------- #

title = doc.add_paragraph()
title.paragraph_format.space_before = Pt(64)
title.paragraph_format.space_after = Pt(4)
title_run = title.add_run("Technical Architecture\n& Decision Logic")
title_run.bold = True
title_run.font.size = Pt(30)
title_run.font.color.rgb = NAVY

subtitle = doc.add_paragraph()
subtitle.paragraph_format.space_after = Pt(24)
subtitle_run = subtitle.add_run("AI-Assisted 7 Rs Migration Discovery Platform")
subtitle_run.font.size = Pt(14)
subtitle_run.font.color.rgb = BLUE

meta = doc.add_table(rows=0, cols=2)
meta.autofit = False
for label, value in [
    ("Source folder", str(ROOT)),
    ("Repository", "github.com/shravan1-ctrl/flexing · main · commit fbab1c2"),
    ("Prepared for", "Engineering, platform, security and client architecture reviewers"),
    ("Document", "7Rs_Technical_Architecture.docx"),
    ("Generated", date.today().strftime("%d %B %Y")),
    ("Scope", "How it is built, how a decision is produced, where state lives"),
]:
    cells = meta.add_row().cells
    cells[0].text = label
    cells[1].text = value
    for run in cells[0].paragraphs[0].runs:
        run.bold = True
        run.font.size = Pt(9)
    for run in cells[1].paragraphs[0].runs:
        run.font.size = Pt(9)
    cells[0].width = Inches(1.35)
    cells[1].width = Inches(6.0)
    shade_cell(cells[0], "F1F5F9")

add_callout(
    doc,
    "Two runtimes, one engine.",
    "The Streamlit dashboard (app.py) is a stateless demo surface. The FastAPI service "
    "(r_service.py) is the governed system of record. Both import classifier.py, but they "
    "share no database and no session. This document covers both, plus the scoring method "
    "in Appendix A.",
    fill="FFF7ED",
    border="FED7AA",
)

doc.add_paragraph().add_run().add_break(WD_BREAK.PAGE)

# --------------------------------------------------------------------------- #
# Contents
# --------------------------------------------------------------------------- #

doc.add_heading("Contents", level=1)
contents = [
    "Purpose and audience",
    "System at a glance",
    "Component inventory",
    "Deployment topology",
    "End-to-end flows",
    "Decision pipeline",
    "The two-agent chain",
    "Data model and state invariants",
    "API surface",
    "Security and trust boundaries",
    "Failure modes and degradation",
    "Limitations and extension points",
    "Change map",
    "Appendix A · Scoring method",
]
for index, item in enumerate(contents, start=1):
    paragraph = doc.add_paragraph()
    paragraph.paragraph_format.space_after = Pt(2)
    if not item.startswith("Appendix"):
        number = paragraph.add_run(f"{index:02d}   ")
        number.bold = True
        number.font.color.rgb = BLUE
    paragraph.add_run(item)

doc.add_paragraph().add_run().add_break(WD_BREAK.PAGE)

# --------------------------------------------------------------------------- #
# 1. Purpose
# --------------------------------------------------------------------------- #

doc.add_heading("1. Purpose and audience", level=1)
doc.add_paragraph(
    "This document explains how the 7 Rs platform is assembled, how a raw application row "
    "becomes a governed decision, where every piece of state lives, and which levers to turn "
    "when the behaviour needs to change. It is the technical companion to the integration "
    "guide, which covers installation and external usage."
)
add_bullets(
    doc,
    [
        "Architecture reviewers|Figures 1–3 plus the component inventory in section 3.",
        "Engineers integrating or extending|Sections 5–9: pipeline, agents, data model, API.",
        "Security and audit|Sections 10–12: trust boundaries, failure behaviour, limitations.",
        "Architects calibrating decisions|Appendix A: every weight, the confidence formula and worked examples.",
    ],
)
doc.add_paragraph(
    "Out of scope: the model provider's own behaviour, cloud landing-zone design, and the "
    "migration execution plan. The platform recommends and records; it does not move workloads."
)

# --------------------------------------------------------------------------- #
# 2. System at a glance
# --------------------------------------------------------------------------- #

doc.add_heading("2. System at a glance", level=1)
doc.add_paragraph(
    "There are two deployable surfaces. The dashboard is for showing and exploring a portfolio; "
    "the service is for running, reviewing and signing off one. Both use the same deterministic "
    "rule book, so a decision shown in a demo and a decision recorded in an audit run cannot "
    "silently disagree on the same inputs."
)
add_table(
    doc,
    ["Aspect", "Streamlit dashboard", "FastAPI review service"],
    [
        ["Entry point", "app.py · streamlit run app.py", "r_service.py · uvicorn r_service:app"],
        ["State", "Browser session only; overrides reset on data change", "SQLite file at R_SERVICE_DB"],
        ["Classification", "One demo or live call per row", "Demo rules, or classifier + verifier chain"],
        ["Human sign-off", "Optional override dropdown, unrecorded", "Mandatory queue, reviewer + timestamp + audit"],
        ["Gating", "None", "Threshold, compliance, verifier, review-all"],
        ["Outputs", "On-screen portfolio + CSV download", "Reviewed CSV, dependency report, graph HTML"],
        ["Auth", "None (public demo by design)", "Optional X-API-Key on /v1/*; /review/* open"],
        ["Typical use", "Client demo, quick triage", "Governed run, audit trail, migration sequencing"],
    ],
    widths=[1.2, 2.75, 2.95],
)

add_callout(
    doc,
    "Why split them?",
    "A demo should never require a database, a key or a reviewer. A governed decision should "
    "never be a browser-session artefact. Keeping the surfaces separate lets each be correct "
    "for its purpose while sharing the decision module.",
)

add_figure(
    doc,
    "fig1_architecture.png",
    "Figure 1 — Discovery sources feed the inventory CSV; the service classifies, gates, "
    "stores and exports; the dashboard is an independent, stateless view of the same engine.",
    "The service owns state; the gateway is reached only in live mode; the dashboard shares "
    "the rule book but no database; every output is derived on read.",
)

# --------------------------------------------------------------------------- #
# 3. Component inventory
# --------------------------------------------------------------------------- #

doc.add_heading("3. Component inventory", level=1)
add_table(
    doc,
    ["Module", "Responsibility", "Depends on"],
    [
        ["app.py", "Streamlit dashboard: KPI cards, 7 Rs chart, waves, review cards, session overrides, CSV export.", "classifier, pandas, plotly, streamlit"],
        ["classifier.py", "Rule book, guardrail, numeric signals, confidence, reasoning, risks, live JSON contract, normalisation.", "Standard library only"],
        ["discovery_schema.py", "Alias mapping from CMDB-style headers to the 10-column schema; cleaning; required-field validation.", "pandas"],
        ["r_agents.py", "Classifier agent + verifier agent over an OpenAI-compatible API; strict JSON normalisation; fallback.", "openai, classifier"],
        ["r_service.py", "FastAPI app, gate, SQLite store, review UI, exports, dependency endpoints, API key check.", "fastapi, pandas, classifier, discovery_schema, r_agents, dependency_map"],
        ["dependency_map.py", "Edge normalisation and validation, SCC cycles, levels, transitive blast radius, sequence, Plotly HTML.", "pandas, plotly"],
        ["r_client.py", "CLI: serve, health, classify, runs, pending, review, export, deps, deps-export, deps-map.", "httpx, pandas, python-dotenv"],
    ],
    widths=[1.3, 4.0, 1.6],
)
doc.add_paragraph(
    "The import graph is deliberately acyclic: classifier.py has no project imports; "
    "discovery_schema and dependency_map are leaf utilities; r_agents builds on classifier; "
    "r_service composes all of them; app.py imports classifier only. r_client reaches the "
    "system over HTTP, never by importing the service."
)

# --------------------------------------------------------------------------- #
# 4. Deployment topology
# --------------------------------------------------------------------------- #

doc.add_heading("4. Deployment topology", level=1)
doc.add_heading("4.1 Runtime processes", level=2)
add_bullets(
    doc,
    [
        "Dashboard|One Streamlit process, default port 8501. Stateless between sessions; "
        "live API keys live in session state and are never written to disk.",
        "Service|One FastAPI/uvicorn process, default port 8000. Owns the SQLite file and the "
        "optional provider key. Run exactly one worker: SQLite is the store, not a shared server.",
        "Provider|Reached outbound only in live mode, from the service or the dashboard process. "
        "Demo mode and dependency mapping make no external calls.",
    ],
)
add_callout(
    doc,
    "Single-worker constraint.",
    "Multiple uvicorn workers would open independent SQLite connections to the same file and "
    "increase lock contention without adding safety. Scale up, not out, until the store moves "
    "to PostgreSQL.",
)

doc.add_heading("4.2 Configuration surface", level=2)
add_table(
    doc,
    ["Variable", "Read by", "Effect"],
    [
        ["R_SERVICE_DB", "r_service", "SQLite path · default ./r_service.db; parent folder is created at import"],
        ["R_API_KEY", "r_service", "When set, every /v1/* call must send X-API-Key; /review/* stays open"],
        ["R_LLM_API_KEY", "r_service, r_agents", "Enables the live engine; empty means demo even if engine=live is requested"],
        ["R_LLM_BASE_URL", "r_service, r_agents", "Any OpenAI-compatible gateway; empty means api.openai.com"],
        ["R_LLM_MODEL", "r_service", "Model id sent to the gateway · default gpt-4o-mini"],
        ["R_CONFIDENCE_THRESHOLD", "r_service", "Auto-approval bar · code default 0.8; .env.example ships 0.9"],
        ["OPENAI_API_KEY / GEMINI_API_KEY", "app.py", "Optional dashboard defaults for the sidebar key field"],
    ],
    widths=[2.0, 1.35, 3.55],
)
doc.add_paragraph(
    "Environment is read once at import. .env is loaded by r_service.py and r_client.py when "
    "python-dotenv is installed; real environment variables take precedence over the file."
)

doc.add_heading("4.3 Storage and artefacts", level=2)
add_bullets(
    doc,
    [
        "SQLite|Runs, applications, audit rows, dependency edges and upload metadata. Created at import with CREATE TABLE IF NOT EXISTS, so an existing database gains new tables automatically.",
        "Exports|Generated per request from current state; nothing is cached on disk, so an export always matches the latest decision.",
        "Graph|Rendered to HTML in memory with Plotly; the standalone file and the served endpoint are the same document.",
    ],
)

# --------------------------------------------------------------------------- #
# 5. End-to-end flows
# --------------------------------------------------------------------------- #

doc.add_heading("5. End-to-end flows", level=1)
doc.add_paragraph(
    "Four flows matter. Each is short, synchronous and observable from the UI or the CLI."
)

doc.add_heading("5.1 Dashboard: inventory to portfolio", level=2)
add_numbered(
    doc,
    [
        "Configure|Sidebar selects engine (demo or live), provider, key, model and data source.",
        "Load|Built-in sample or uploaded CSV is read as UTF-8 with BOM tolerance.",
        "Prepare|prepare_frame lowercases headers, defaults missing optional columns, strips % and commas, clips CPU, suffixes duplicate IDs, and drops rows with no name, stack or hosting.",
        "Fingerprint|A SHA-256 of the prepared records keys the demo cache and invalidates overrides when the data changes.",
        "Classify|Demo results come from st.cache_data. Live runs classify one row per call with a progress bar; failures fall back to demo and are labelled.",
        "Merge|AI result and session override are combined into an analysis frame; final_r = override or ai_r.",
        "Render|KPIs, chart, waves, watchlist, filters and cards all read from that one frame.",
        "Export|The CSV is rebuilt from the same frame, so overrides appear everywhere at once.",
    ],
)

doc.add_heading("5.2 Service: creating a governed run", level=2)
add_numbered(
    doc,
    [
        "Request|POST /v1/runs/csv with the file body and query parameters, or POST /v1/runs with canonical JSON rows.",
        "Map|discovery_schema.map_frame aligns aliases and reports matched, defaulted and missing columns; required fields are enforced.",
        "Classify|For each row: guardrail, then demo rules or the two-agent chain (section 6).",
        "Gate|_gate decides auto_approved or pending_review and records every reason (section 6.4).",
        "Persist|One runs row, one apps row per application, both AI and verifier values preserved.",
        "Respond|Summary with run_id, counts and /review/{run_id}; the caller never waits for humans.",
    ],
)

doc.add_heading("5.3 Service: review and override", level=2)
add_numbered(
    doc,
    [
        "Open|GET /review/{run_id} renders cards with facts, reasoning, risks, verifier opinion and dependency impact.",
        "Decide|The form or POST /v1/runs/{run}/apps/{id}/review submits decision, reviewer and comment.",
        "Validate|The decision must normalise to one of the 7 Rs and the reviewer must be non-empty; anything else returns 422.",
        "Classify status|If the decision equals ai_r the row becomes approved; otherwise overridden. ai_r is never changed.",
        "Audit|A row is appended to audit with actor, comment and UTC timestamp.",
        "Recompute|Summaries, exports and dependency reports are computed on read, so the override is reflected immediately.",
    ],
)

doc.add_heading("5.4 Service: dependencies", level=2)
add_numbered(
    doc,
    [
        "Upload|POST /v1/runs/{run}/dependencies accepts CSV or JSON; column aliases are mapped and edges are validated against the run's app_ids.",
        "Replace|Edges for the run are replaced in one transaction; the upload row records accepted and ignored counts.",
        "Compute|On read, build_dependency_report merges SCCs, levels, transitive dependents and retire blockers.",
        "Serve|JSON summary, CSV export and the Plotly HTML graph are all derived from the same computation.",
    ],
)

# --------------------------------------------------------------------------- #
# 6. Decision pipeline
# --------------------------------------------------------------------------- #

doc.add_heading("6. Decision pipeline", level=1)
doc.add_paragraph(
    "The per-row pipeline is identical in both runtimes except for the gate, which exists only "
    "in the service. The guardrail runs before any scoring or network call."
)

doc.add_heading("6.1 Ingest and normalisation", level=2)
add_bullets(
    doc,
    [
        "Required|app_id, app_name, avg_cpu_pct, active_users_90d. Missing optional fields are defaulted and disclosed.",
        "Numeric cleaning|\"18%\" → 18, \"1,200\" → 1200, unparseable values become missing rather than zero.",
        "Identity|Duplicate app_ids are suffixed -2, -3 so dependency joins cannot silently collapse rows.",
        "Blanks|A blank usage cell stays missing. It is never treated as evidence of zero.",
    ],
)

doc.add_heading("6.2 Guardrail", level=2)
doc.add_paragraph(
    "The rule is simple; the implementation detail is not. Both values must be genuinely "
    "present (a digit in the raw cell) and then satisfy active_users_90d == 0 and "
    "avg_cpu_pct <= 2. On match the row is Retire at 99% with no API call, and the reasoning "
    "names the threshold explicitly."
)
add_code(
    doc,
    """# classifier.py
def _is_guardrail(row):
    if not _has_number(row, "active_users_90d") or not _has_number(row, "avg_cpu_pct"):
        return False
    return _number(row["active_users_90d"], -1) == 0 and _number(row["avg_cpu_pct"], 101) <= 2""",
)

doc.add_heading("6.3 Engine selection", level=2)
add_table(
    doc,
    ["engine", "Behaviour", "Network", "On failure"],
    [
        ["demo", "Deterministic weighted rule book; identical inputs give identical output.", "None", "Not applicable"],
        ["live", "classifier agent, then verifier agent (verify=true).", "2 calls per row", "Classify failure → demo fallback, labelled; verifier failure → human review"],
        ["live, verify=false", "Classifier agent only.", "1 call per row", "Demo fallback, labelled"],
    ],
    widths=[1.2, 3.0, 1.0, 2.2],
)

add_figure(
    doc,
    "fig2_pipeline.png",
    "Figure 2 — Guardrail short-circuits the engine but not the gate: a compliance-scoped "
    "retirement can still be routed to a human. Overrides are stored beside the AI value.",
    "The amber path is the shortcut — a guardrail match skips the engine but never the policy "
    "gate. Purple is the only place a human changes the outcome, and the AI value survives it.",
)

doc.add_heading("6.4 Gate", level=2)
doc.add_paragraph(
    "The gate is a policy function, not a model. It collects reasons; any reason means "
    "pending_review. With no reasons, the row is auto_approved and final_r is set to the AI value."
)
add_table(
    doc,
    ["Condition", "Effect"],
    [
        ["review_all is true", "Every row goes to review, regardless of confidence"],
        ["compliance_notes is not blank / none / internal only / unknown / n/a", "Human review"],
        ["AI confidence < threshold", "Human review, with the percentage and bar recorded"],
        ["Verifier disagrees", "Human review, naming the verifier's suggested R"],
        ["Verifier confidence < 0.60", "Human review"],
        ["AI or verifier call failed", "Human review with a labelled fallback"],
        ["None of the above", "auto_approved · final_r set"],
    ],
    widths=[4.6, 2.3],
)
add_callout(
    doc,
    "Order matters.",
    "Because compliance is checked independently of confidence, a guardrail retirement with "
    "PCI scope still needs a human. That is intentional: the guardrail answers \"is anything "
    "using it?\", not \"are we allowed to switch it off?\".",
)

# --------------------------------------------------------------------------- #
# 7. Agents
# --------------------------------------------------------------------------- #

doc.add_heading("7. The two-agent chain", level=1)
doc.add_paragraph(
    "In live mode the service uses two calls per application. Both are temperature 0, JSON-only, "
    "and defensive about gateway quirks."
)
add_table(
    doc,
    ["Step", "Input", "Output contract", "Failure handling"],
    [
        ["Classifier", "The inventory row as JSON + system prompt with the 7 definitions and 4 rules", "primary_r, confidence_score, reasoning, migration_risks", "Exception → demo fallback labelled; row to review"],
        ["Verifier", "The same row + the classifier's proposal", "agrees, suggested_r, confidence, concerns[0–4]", "Exception → no verifier opinion; row to review"],
    ],
    widths=[1.1, 2.4, 2.2, 1.6],
)
doc.add_paragraph(
    "Normalisation is strict by design: primary_r is alias-mapped (lift-and-shift, decommission, "
    "SaaS, re-architect…), an unknown value raises rather than guesses, confidence accepts 0–1 "
    "or 0–100 and is clamped, and empty reasoning raises. If a gateway rejects "
    "response_format=json_object, the call is retried once without it."
)

# --------------------------------------------------------------------------- #
# 8. Data model
# --------------------------------------------------------------------------- #

doc.add_heading("8. Data model and state invariants", level=1)
add_bullets(
    doc,
    [
        "AI value is immutable|ai_r, ai_confidence, ai_reasoning and ai_risks are written once and never updated by a review.",
        "Final value is nullable|final_r is set at auto-approval or at human review. Before that, exports and dependency reports fall back to ai_r for planning.",
        "Status lifecycle|pending_review → approved or overridden; auto_approved is terminal. A re-review of a decided row is allowed and appends another audit record.",
        "Audit is append-only|Every decision writes actor, action, comment and UTC timestamp; nothing is deleted or edited.",
        "Dependencies are per run|Edges are scoped by run_id and replaced atomically on upload, so a re-upload cannot leave a half-old graph.",
        "Reports are computed|Sequence, blast radius and blockers are derived from current final decisions on every read.",
    ],
)

add_figure(
    doc,
    "fig3_data_model.png",
    "Figure 3 — Five tables. The AI proposal and the final decision are separate columns by "
    "design; the audit table is append-only.",
    "Two columns carry the story: ai_r is what the model said, final_r is what the organisation "
    "decided. audit records who changed it, when and why.",
)

# --------------------------------------------------------------------------- #
# 9. API
# --------------------------------------------------------------------------- #

doc.add_heading("9. API surface", level=1)
add_table(
    doc,
    ["Method", "Path", "Purpose", "Auth"],
    [
        ["GET", "/v1/health", "Liveness and configuration flags", "Public"],
        ["POST", "/v1/runs/csv", "Create a run from a CSV body", "X-API-Key"],
        ["POST", "/v1/runs", "Create a run from canonical JSON rows", "X-API-Key"],
        ["GET", "/v1/runs", "Recent runs (max 25)", "X-API-Key"],
        ["GET", "/v1/runs/{run}", "Counts and state summary", "X-API-Key"],
        ["GET", "/v1/runs/{run}/apps", "Rows, optionally filtered by status", "X-API-Key"],
        ["POST", "/v1/runs/{run}/apps/{id}/review", "Approve or override with reviewer and comment", "X-API-Key"],
        ["POST", "/v1/runs/{run}/dependencies", "Upload or replace dependency edges", "X-API-Key"],
        ["GET", "/v1/runs/{run}/dependencies", "Sequence, hubs, cycles, blockers", "X-API-Key"],
        ["GET", "/v1/runs/{run}/export", "Reviewed decisions CSV", "X-API-Key"],
        ["GET", "/review/{run}", "Browser queue", "Public"],
        ["GET", "/review/{run}/export", "Reviewed CSV for the browser", "Public"],
        ["GET", "/review/{run}/dependencies/map", "Interactive dependency graph", "Public"],
    ],
    widths=[0.7, 2.7, 2.6, 0.9],
)
doc.add_paragraph(
    "The /review/* aliases exist so a browser link never depends on an API header. Treat them "
    "as network- or SSO-protected; they are not authenticated by the service itself."
)

# --------------------------------------------------------------------------- #
# 10. Security
# --------------------------------------------------------------------------- #

doc.add_heading("10. Security and trust boundaries", level=1)
add_table(
    doc,
    ["Boundary", "Current control", "Residual risk"],
    [
        ["Discovery tool → API", "Shared X-API-Key header when R_API_KEY is set", "Key rotation and per-client identity are manual"],
        ["Browser → /review", "None in the app", "Must sit behind SSO, VPN or a reverse proxy"],
        ["Service → provider", "TLS via the OpenAI-compatible client", "Row text leaves the network in live mode"],
        ["Secrets at rest", "Environment variables or .env", ".env must never be committed; dashboard keys are session-only"],
        ["Audit integrity", "Append-only table in SQLite", "File-level access is the only protection; back it up"],
        ["Dependency data", "Validated against run app_ids", "Semantic accuracy of edges is the uploader's responsibility"],
    ],
    widths=[1.6, 2.6, 2.6],
)
doc.add_paragraph(
    "Live mode sends each application row to the provider. Before enabling it, confirm that "
    "compliance_notes and business_context are permitted to leave your network. Demo mode sends "
    "nothing and is safe for restricted demos."
)

# --------------------------------------------------------------------------- #
# 11. Failure modes
# --------------------------------------------------------------------------- #

doc.add_heading("11. Failure modes and degradation", level=1)
add_table(
    doc,
    ["Failure", "System behaviour", "Operator sees"],
    [
        ["Provider timeout / 5xx", "Demo result substituted, mode=demo-fallback", "Labelled card + run-level warning"],
        ["Invalid JSON or unknown R", "Exception caught; demo fallback", "Row pending with AI call failure reason"],
        ["Verifier fails", "Classifier result kept, no verifier opinion", "Row pending review"],
        ["Missing usage columns", "Scored on architecture/context, confidence capped at 0.70", "Caveat appended to reasoning"],
        ["Duplicate app_id", "Suffixed deterministically", "Distinct rows in the table"],
        ["Unknown dependency app", "Edge ignored and counted", "422 if all edges unknown; otherwise accepted count + ignored count"],
        ["Unknown run / app", "404 with the identifier", "Error detail"],
        ["Invalid review decision", "422 listing the 7 valid Rs", "Error detail"],
        ["Concurrent writers", "SQLite locking under one worker", "Possible 500 under load; not designed for horizontal scale"],
    ],
    widths=[1.9, 2.7, 2.2],
)

# --------------------------------------------------------------------------- #
# 12. Limits
# --------------------------------------------------------------------------- #

doc.add_heading("12. Limitations and extension points", level=1)
add_table(
    doc,
    ["Area", "Current state", "Natural next step"],
    [
        ["Store", "SQLite, single worker", "PostgreSQL + migrations + row-level locking"],
        ["Review auth", "Open browser routes", "OIDC/SSO with reviewer identity and roles"],
        ["Notifications", "None", "Email/Teams webhook on new pending run"],
        ["Dependency policy", "Warns on blocked retirements", "Hard gate on Retire while active dependents exist"],
        ["Migration waves", "Derived from R and dependency level", "Constraint-aware waves with capacity and budget"],
        ["Prompt control", "Prompt text in code", "Versioned prompt registry and evaluation set"],
        ["Data protection", "Raw row text to provider", "Field allow-list or on-prem model"],
        ["Scale", "Hundreds to low thousands of rows per run", "Batched queues and async job status"],
    ],
    widths=[1.35, 2.7, 2.75],
)

# --------------------------------------------------------------------------- #
# 13. Change map
# --------------------------------------------------------------------------- #

doc.add_heading("13. Change map", level=1)
add_table(
    doc,
    ["To change…", "Edit"],
    [
        ["Rule weights, priors or new signals", "classifier.py · RULES, PRIORS, _score_row"],
        ["Confidence behaviour", "classifier.py · _confidence"],
        ["Risk text and conditional risks", "classifier.py · BASE_RISKS, RISK_CONDITIONS"],
        ["Live prompt or JSON contract", "classifier.py · LIVE_SYSTEM_PROMPT, _normalise_live_payload"],
        ["Verifier behaviour", "r_agents.py · VERIFIER_PROMPT, verify_application"],
        ["Auto-approval policy", "r_service.py · _gate"],
        ["Table schema", "r_service.py · _SCHEMA (additive only; no migration tool yet)"],
        ["Header aliases", "discovery_schema.py · ALIASES"],
        ["Graph metrics or layout", "dependency_map.py · build_dependency_report, _force_layout"],
        ["CLI commands", "r_client.py · build_parser and cmd_* functions"],
        ["Dashboard sections", "app.py · tabs and KPI blocks"],
    ],
    widths=[3.0, 3.8],
)

doc.add_paragraph(
    "One rule when editing: keep the guardrail, the gate and the AI/final split intact. Those "
    "three invariants are what make a decision defensible; everything else is tuning."
)

# --------------------------------------------------------------------------- #
# Appendix A - scoring
# --------------------------------------------------------------------------- #

doc.add_heading("Appendix A · Scoring method", level=1)
doc.add_paragraph(
    "This appendix is written to be lifted into a client pack. It describes the deterministic "
    "engine used in demo mode, which is also the fallback for live mode. Live mode follows the "
    "same guardrail and gate but replaces the scoring step with the two-agent chain."
)

doc.add_heading("A.1 Order of operations", level=2)
add_numbered(
    doc,
    [
        "Guardrail|0 users and ≤2% CPU → Retire 99%, no scoring and no API call.",
        "Score|Start from priors, add weighted keyword and numeric evidence across all seven Rs.",
        "Rank|Highest score wins; ties break by prior.",
        "Confidence|A function of winner strength and separation from the runner-up.",
        "Explain|The top three evidence notes become the reasoning; risks are base + conditional.",
    ],
)

doc.add_heading("A.2 Keyword weights", level=2)
doc.add_paragraph(
    "Each rule is a regex with a weight and a scope. Generic words are cheap; decisive facts are "
    "expensive. Scoped rules only read the named column, so a passing mention in a project note "
    "cannot masquerade as an architecture fact."
)
add_table(
    doc,
    ["R", "Strongest signals (weight)", "Supporting signals"],
    [
        ["Rehost", "lift-and-shift 3.5 · as-is 2.5 · colocation 3.0", "VMware/physical 1.0 · IIS/.NET/SQL 2016 0.5"],
        ["Replatform", "managed DB/containers 4.0 · licence costs 3.0", "modernise 1.5 · Oracle/SQL Server 1.0 · stable 1.0 · Java/Spring/Tomcat 0.5"],
        ["Refactor", "microservices / re-architect / rewrite 5.0 · autoscaling 3.5", "capacity pain 2.5 · flagship revenue 2.0"],
        ["Repurchase", "named SaaS (Workday, ServiceNow, Salesforce, M365) 4.5", "replace with 2.5 · homegrown 1.0"],
        ["Retire", "decommissioned / end-of-life 3.5 · zero traffic 3.5", "replaced by 3.0 · unsupported runtime 1.0"],
        ["Retain", "mainframe / z-OS 6.0 · edge/IoT 4.0 · OT safety 4.0", "mission-critical 2.5 · latency 2.5 · residency 3.0 · SOX 1.0"],
        ["Relocate", "VMware Cloud / VCF 4.5 · Kubernetes hosting 4.0", "zero code changes 2.5 · EKS/AKS/GKE 3.0 · lease exit 1.5"],
    ],
    widths=[0.95, 3.15, 2.75],
)
doc.add_paragraph(
    "Field scoping: Kubernetes only counts under Relocate when it appears in hosting_env; "
    "mainframe and edge only under Retain from hosting_env; Oracle/SQL Server only under "
    "Replatform from the database column."
)

doc.add_heading("A.3 Numeric signals and priors", level=2)
add_table(
    doc,
    ["Signal", "Effect"],
    [
        ["0 active users", "+6.0 Retire"],
        ["0 users and ≤2% CPU", "+1.5 more Retire"],
        ["≤2 users", "+1.5 Retire"],
        ["CPU ≥ 80%", "+2.5 Refactor"],
        ["CPU 60–79%", "+1.0 Refactor"],
        ["CPU < 40%", "+0.5 Rehost"],
        ["≥10,000 users", "+1.5 Refactor"],
        ["PCI and residency both present", "+1.0 Retain"],
    ],
    widths=[3.2, 3.6],
)
doc.add_paragraph(
    "Priors break ties only: Rehost 0.35, Replatform 0.15, Relocate 0.10, Refactor 0.10, "
    "Retain 0.05, Retire 0.05, Repurchase 0.05. With no signals, Rehost wins — the lowest-risk "
    "default rather than an exotic guess."
)

doc.add_heading("A.4 Confidence formula", level=2)
add_code(
    doc,
    """confidence = 0.62
           + 0.05  × min(winner_score, 3.0)      # absolute strength (capped)
           + 0.035 × min(margin, 4.0)            # separation from runner-up
           + 0.02  × log1p(winner_score)         # diminishing returns
clamp to 0.58 … 0.97
cap at 0.70 when active_users_90d or avg_cpu_pct is missing""",
)
doc.add_paragraph(
    "Confidence measures strength and separation of evidence, not model self-belief. A 9.4 vs 9.2 "
    "split scores far lower than 9.4 vs 1.4, which is what makes the review queue selective."
)

doc.add_heading("A.5 Worked examples", level=2)
add_table(
    doc,
    ["Application", "Evidence that mattered", "Result"],
    [
        [
            "APP-006 ERP Finance",
            "VMware Cloud on AWS 4.5 + zero changes 2.5 + lease expires 1.5 + vSphere 0.8; SOX adds 1.0 to Retain",
            "Relocate 9.4 vs Retain 3.0 · margin 6.4 · 96%",
        ],
        [
            "APP-002 Core Banking Ledger",
            "mainframe 6.0 + mission-critical 2.5 + regulatory 2.0 + latency 2.5 + lock-in 1.0 + SOX 1.0 + PCI/residency 1.0",
            "Retain 18.1 vs Refactor 2.6 · margin 15.5 · 97%",
        ],
        [
            "APP-010 Flash Training",
            "0 users and 0% CPU — guardrail short-circuits scoring",
            "Retire · 99% · no API call",
        ],
    ],
    widths=[1.55, 3.75, 1.6],
)
doc.add_paragraph(
    "The sample portfolio also demonstrates the breadth: Repurchase (APP-001, APP-008), Refactor "
    "(APP-003), Replatform (APP-004, APP-011), Relocate (APP-006, APP-009), Rehost (APP-007), "
    "Retain (APP-002, APP-012) and guardrail Retire (APP-005, APP-010)."
)

doc.add_heading("A.6 Calibration and limits", level=2)
add_bullets(
    doc,
    [
        "Expert-authored|Weights encode a v1 architect's judgement; they are not trained on outcomes.",
        "Heuristic confidence|0.96 means strong, well-separated evidence, not a calibrated probability.",
        "Literal matching|Negation is not parsed; \"not ready for microservices\" still matches microservices. Low margins and compliance scope exist to catch this.",
        "Calibration path|Label 30–50 real applications, compare to the engine, and tune RULES and priors. The structure supports it; only the numbers change.",
    ],
)

doc.add_heading("A.7 Presenting the method", level=2)
add_bullets(
    doc,
    [
        "Start with the guardrail|A zero-usage, near-zero-CPU application is retired at 99% "
        "before any model is called. It is the one rule nobody argues with.",
        "Then show the evidence|Each R accumulates named signals with weights. The reasoning "
        "line names the two or three items that actually moved the decision.",
        "Treat confidence as separation|The number reports how far ahead the winner is, not "
        "the model's mood. Close calls are exactly the ones sent to a human.",
        "End on accountability|An override keeps the AI value, the reviewer, the comment and "
        "the timestamp. Nothing is silently rewritten, and every decision has a name on it.",
    ],
)
doc.add_paragraph(
    "That is the whole answer: a rule anyone can audit, a number that reflects evidence rather "
    "than enthusiasm, and a queue where a person signs off before anything is switched off."
)


doc.core_properties.title = "7 Rs Migration Platform — Technical Architecture & Decision Logic"
doc.core_properties.subject = "Internals, flows, data model and scoring method"
doc.core_properties.author = "Everest DX"
doc.core_properties.comments = f"Source files: {ROOT}"

OUT.parent.mkdir(parents=True, exist_ok=True)
doc.save(OUT)
print(f"Wrote {OUT}")
print(f"Size: {OUT.stat().st_size:,} bytes")
