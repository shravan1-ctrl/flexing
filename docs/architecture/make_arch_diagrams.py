"""Render the architecture diagrams as crisp PNGs for the Word document."""

from __future__ import annotations

import math
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

OUT = Path(__file__).resolve().parent
OUT.mkdir(parents=True, exist_ok=True)

S = 2  # supersampling factor

NAVY = "#0F172A"
SLATE = "#334155"
MUTED = "#64748B"
LINE = "#94A3B8"
BLUE = "#1D4ED8"
BLUE_BG = "#EFF6FF"
BLUE_LINE = "#BFDBFE"
GREEN = "#047857"
GREEN_BG = "#ECFDF5"
GREEN_LINE = "#A7F3D0"
AMBER = "#B45309"
AMBER_BG = "#FFFBEB"
AMBER_LINE = "#FDE68A"
RED = "#B91C1C"
RED_BG = "#FEF2F2"
RED_LINE = "#FECACA"
PURPLE = "#6D28D9"
PURPLE_BG = "#F5F3FF"
PURPLE_LINE = "#DDD6FE"
GREY_BG = "#F8FAFC"
GREY_LINE = "#E2E8F0"

FONT_DIR = Path(r"C:\Windows\Fonts")


def font(size: int, bold: bool = False) -> ImageFont.FreeTypeFont:
    name = "segoeuib.ttf" if bold else "segoeui.ttf"
    path = FONT_DIR / name
    if not path.exists():
        path = FONT_DIR / ("arialbd.ttf" if bold else "arial.ttf")
    return ImageFont.truetype(str(path), size * S)


class Canvas:
    def __init__(self, width: int, height: int) -> None:
        self.w = width
        self.h = height
        self.img = Image.new("RGB", (width * S, height * S), "white")
        self.d = ImageDraw.Draw(self.img)
        self.f_title = font(24, True)
        self.f_head = font(22, True)
        self.f_subhead = font(18, True)
        self.f_body = font(17)
        self.f_small = font(14)
        self.f_tiny = font(12)

    def box(
        self,
        x: float,
        y: float,
        w: float,
        h: float,
        fill: str = "white",
        outline: str = GREY_LINE,
        width: int = 2,
        radius: int = 14,
        dashed: bool = False,
    ) -> None:
        b = [x * S, y * S, (x + w) * S, (y + h) * S]
        if dashed:
            if fill != "white":
                self.d.rounded_rectangle(b, radius=radius * S, fill=fill)
            self._dashed_round_rect(b, radius * S, outline, width * S)
            return
        self.d.rounded_rectangle(b, radius=radius * S, fill=fill, outline=outline, width=width * S)

    def _dashed_round_rect(self, b, radius, color, width, dash=10, gap=7):
        x0, y0, x1, y1 = b
        dash, gap, width = dash * S, gap * S, max(1, int(width))
        for (ax, ay, bx, by) in (
            (x0 + radius, y0, x1 - radius, y0),
            (x0 + radius, y1, x1 - radius, y1),
            (x0, y0 + radius, x0, y1 - radius),
            (x1, y0 + radius, x1, y1 - radius),
        ):
            self._dashed_line(ax, ay, bx, by, color, width, dash, gap)
        r = radius
        for (cx, cy, start, end) in (
            (x0 + r, y0 + r, 180, 270),
            (x1 - r, y0 + r, 270, 360),
            (x1 - r, y1 - r, 0, 90),
            (x0 + r, y1 - r, 90, 180),
        ):
            self.d.arc([cx - r, cy - r, cx + r, cy + r], start, end, fill=color, width=width)

    def _dashed_line(self, x1, y1, x2, y2, color, width, dash, gap):
        length = math.hypot(x2 - x1, y2 - y1)
        if length == 0:
            return
        ux, uy = (x2 - x1) / length, (y2 - y1) / length
        pos = 0.0
        while pos < length:
            end = min(pos + dash, length)
            self.d.line([x1 + ux * pos, y1 + uy * pos, x1 + ux * end, y1 + uy * end], fill=color, width=width)
            pos = end + gap

    def line(self, x1, y1, x2, y2, color=LINE, width=3, dashed=False):
        if dashed:
            self._dashed_line(x1 * S, y1 * S, x2 * S, y2 * S, color, width * S, 9 * S, 6 * S)
        else:
            self.d.line([x1 * S, y1 * S, x2 * S, y2 * S], fill=color, width=width * S)

    def text(self, x, y, text, f=None, fill=SLATE, anchor="la", spacing=4):
        f = f or self.f_body
        self.d.multiline_text((x * S, y * S), text, font=f, fill=fill, anchor=anchor,
                              spacing=spacing * S, align="left" if anchor[0] == "l" else "center")

    def wrapped(self, x, y, w, text, f=None, fill=SLATE, anchor="mm", spacing=4, align="center"):
        f = f or self.f_body
        lines = []
        for para in text.split("\n"):
            words, line = para.split(), ""
            for word in words:
                trial = (line + " " + word).strip()
                if self.d.textlength(trial, font=f) <= w * S:
                    line = trial
                else:
                    if line:
                        lines.append(line)
                    line = word
            lines.append(line)
        self.d.multiline_text((x * S, y * S), "\n".join(lines), font=f, fill=fill,
                              anchor=anchor, spacing=spacing * S, align=align)

    def arrow(self, x1, y1, x2, y2, color=LINE, width=3, dashed=False, head=11,
              label=None, label_pos=0.5, label_f=None, label_fill=MUTED, label_dx=0, label_dy=-14):
        x1, y1, x2, y2 = x1 * S, y1 * S, x2 * S, y2 * S
        angle = math.atan2(y2 - y1, x2 - x1)
        hx, hy = math.cos(angle), math.sin(angle)
        head_len = head * S
        bx, by = x2 - hx * head_len, y2 - hy * head_len
        if dashed:
            self._dashed_line(x1, y1, bx, by, color, width * S, 9 * S, 6 * S)
        else:
            self.d.line([x1, y1, bx, by], fill=color, width=width * S)
        half = 5.5 * S
        px, py = -hy, hx
        self.d.polygon(
            [(x2, y2), (bx + px * half, by + py * half), (bx - px * half, by - py * half)],
            fill=color,
        )
        if label:
            mx = x1 + (x2 - x1) * label_pos + label_dx * S
            my = y1 + (y2 - y1) * label_pos + label_dy * S
            f = label_f or self.f_tiny
            tw = self.d.textlength(label, font=f)
            self.d.rectangle([mx - tw / 2 - 6 * S, my - 10 * S, mx + tw / 2 + 6 * S, my + 10 * S], fill="white")
            self.d.text((mx, my), label, font=f, fill=label_fill, anchor="mm")

    def save(self, name):
        path = OUT / name
        self.img.save(path, "PNG", optimize=True)
        print("wrote", path, self.img.size)


# --------------------------------------------------------------------------- #
# Figure 1 - System architecture
# --------------------------------------------------------------------------- #

def figure_architecture():
    c = Canvas(1700, 980)
    c.text(50, 26, "Figure 1  ·  Deployment and component architecture", c.f_title, NAVY)

    c.box(560, 62, 760, 66, fill=GREY_BG, outline=GREY_LINE)
    c.text(940, 84, "LLM gateway  ·  OpenAI-compatible endpoint", c.f_head, NAVY, anchor="mm")
    c.text(940, 108, "OpenAI · Azure OpenAI · Gemini · OpenRouter · corporate proxy", c.f_small, MUTED, anchor="mm")
    c.arrow(940, 128, 940, 186, color=BLUE, dashed=True,
            label="live mode only  ·  classifier → verifier", label_dy=-13)

    c.box(540, 190, 780, 610, fill="#FFFFFF", outline=BLUE_LINE, width=3, radius=20)
    c.text(560, 206, "7 Rs Review Service", c.f_head, BLUE)
    c.text(560, 232, "FastAPI · one process · SQLite system of record", c.f_small, MUTED)

    c.box(570, 262, 720, 54, fill=BLUE_BG, outline=BLUE_LINE)
    c.text(930, 280, "HTTP API   /v1/*", c.f_head, BLUE, anchor="mm")
    c.text(930, 300, "X-API-Key enforced when R_API_KEY is set", c.f_small, MUTED, anchor="mm")

    c.box(570, 336, 350, 226, fill=GREY_BG, outline=GREY_LINE)
    c.text(590, 348, "Decision pipeline", c.f_head, NAVY)
    for i, (label, sub) in enumerate(
        [
            ("1  Guardrail", "0 users & ≤2% CPU → Retire 99%"),
            ("2  Engine", "demo rules  |  classifier → verifier"),
            ("3  Gate", "threshold · compliance · verifier"),
        ]
    ):
        y = 380 + i * 56
        c.box(588, y, 314, 46, fill="white", outline=GREY_LINE, radius=9)
        c.text(600, y + 9, label, c.f_body, SLATE)
        c.text(600, y + 27, sub, c.f_tiny, MUTED)

    c.box(945, 336, 345, 226, fill=GREEN_BG, outline=GREEN_LINE)
    c.text(965, 348, "Dependency engine", c.f_head, GREEN)
    c.wrapped(965, 378, 305,
              "edges → adjacency\nstrongly-connected cycles\nlevels → migration sequence\nblast radius → retire blockers",
              c.f_small, SLATE, anchor="la", align="left", spacing=8)

    c.box(570, 586, 350, 190, fill=PURPLE_BG, outline=PURPLE_LINE)
    c.text(590, 598, "Browser review UI", c.f_head, PURPLE)
    c.text(590, 624, "/review/{run_id}", c.f_small, PURPLE)
    c.wrapped(590, 650, 310,
              "evidence · verifier opinion · dependency impact\napprove / override with reviewer + comment",
              c.f_small, SLATE, anchor="la", align="left", spacing=8)

    c.box(945, 586, 345, 190, fill=AMBER_BG, outline=AMBER_LINE)
    c.text(965, 598, "SQLite store", c.f_head, AMBER)
    c.wrapped(965, 626, 305,
              "runs  ·  apps  ·  audit\ndependency_edges  ·  dependency_uploads\none file, set by R_SERVICE_DB",
              c.f_small, SLATE, anchor="la", align="left", spacing=8)

    c.arrow(930, 316, 930, 336, color=LINE, head=9)
    c.arrow(1120, 316, 1120, 336, color=LINE, head=9)
    c.arrow(760, 562, 760, 586, color=LINE, head=9)
    c.arrow(1118, 562, 1118, 586, color=LINE, head=9)
    c.arrow(920, 470, 945, 470, color=LINE, head=9, width=2)

    # Left: sources
    c.box(40, 262, 210, 210, fill=GREY_BG, outline=GREY_LINE)
    c.text(145, 278, "Discovery sources", c.f_head, NAVY, anchor="mm")
    for i, label in enumerate(["CMDB / SAM export", "Monitoring & APM", "App owner interviews"]):
        c.box(56, 306 + i * 50, 178, 38, fill="white", outline=GREY_LINE, radius=8)
        c.text(145, 325 + i * 50, label, c.f_small, SLATE, anchor="mm")

    c.arrow(250, 367, 300, 367, color=LINE, label="raw data")

    c.box(300, 292, 210, 150, fill=BLUE_BG, outline=BLUE_LINE, width=3)
    c.text(405, 314, "Your discovery tool", c.f_subhead, BLUE, anchor="mm")
    c.wrapped(405, 362, 180,
              "produces the inventory CSV\n(+ optional dependency edges)",
              c.f_small, SLATE, anchor="mm", spacing=6)
    c.arrow(510, 367, 540, 367, color=BLUE, width=4)

    # Right: outputs
    c.box(1350, 262, 310, 250, fill=GREEN_BG, outline=GREEN_LINE)
    c.text(1505, 278, "Decided outputs", c.f_head, GREEN, anchor="mm")
    for i, (label, sub) in enumerate(
        [
            ("Reviewed decisions CSV", "final R + audit fields"),
            ("Dependency report CSV", "sequence · blast radius"),
            ("Interactive graph HTML", "Plotly · standalone"),
        ]
    ):
        c.box(1366, 304 + i * 66, 278, 56, fill="white", outline=GREEN_LINE, radius=9)
        c.text(1378, 312 + i * 66, label, c.f_small, SLATE)
        c.text(1378, 332 + i * 66, sub, c.f_tiny, MUTED)

    c.arrow(1320, 387, 1350, 387, color=GREEN, width=4, label="export")

    c.box(1350, 580, 310, 120, fill=PURPLE_BG, outline=PURPLE_LINE)
    c.text(1505, 598, "Reviewers", c.f_head, PURPLE, anchor="mm")
    c.wrapped(1505, 626, 280,
              "open /review/{run_id}\napprove or override, with a reason",
              c.f_small, SLATE, anchor="mm", spacing=6)
    c.arrow(1350, 640, 1320, 640, color=PURPLE, width=3, label="browser", label_dy=-14)

    # Dashboard lane
    c.box(40, 820, 520, 140, fill="white", outline=GREY_LINE, dashed=True, radius=16)
    c.text(60, 836, "Streamlit dashboard  ·  separate demo surface", c.f_head, NAVY)
    c.wrapped(60, 868, 480,
              "app.py · classification preview, executive KPIs, overrides held in browser session\n"
              "shares classifier.py with the service · no API, no shared database",
              c.f_small, MUTED, anchor="la", align="left", spacing=8)
    c.arrow(300, 820, 300, 801, color=LINE, dashed=True, head=9)
    c.text(316, 812, "imports the same rule book", c.f_tiny, MUTED, anchor="lm")

    c.save("fig1_architecture.png")


# --------------------------------------------------------------------------- #
# Figure 2 - Decision pipeline
# --------------------------------------------------------------------------- #

def figure_pipeline():
    c = Canvas(1700, 1030)
    c.text(50, 26, "Figure 2  ·  Per-application decision pipeline", c.f_title, NAVY)

    y, h = 70, 120
    boxes = [
        (40, "1 · Ingest", "CSV body or JSON batch\nheader mapping applied"),
        (360, "2 · Normalise", "clean %, commas, blanks\nrequired fields checked"),
        (680, "3 · Guardrail", "0 users AND ≤2% CPU\nbefore any API call"),
        (1000, "4 · Engine", "demo rule book\nOR classifier → verifier"),
        (1320, "5 · Gate", "threshold · compliance\nverifier agreement"),
    ]
    for x, title, sub in boxes:
        c.box(x, y, 300, h, fill="white", outline=GREY_LINE)
        c.text(x + 20, y + 18, title, c.f_head, NAVY)
        c.wrapped(x + 20, y + 66, 260, sub, c.f_small, MUTED, anchor="lm", align="left", spacing=6)

    for x in (340, 660, 980, 1300):
        c.arrow(x, y + h / 2, x + 20, y + h / 2, color=LINE, head=9)

    # guardrail yes -> Retire proposal
    c.arrow(830, y + h, 830, 290, color=AMBER, width=3, label="yes", label_dx=-18)
    c.box(680, 290, 300, 70, fill=AMBER_BG, outline=AMBER_LINE)
    c.text(830, 310, "Retire 99%  ·  no API call", c.f_small, AMBER, anchor="mm")
    c.text(830, 334, "guardrail wins; gate still checks compliance", c.f_tiny, MUTED, anchor="mm")

    # retire proposal goes straight to the run record; compliance can still route it to review
    c.arrow(830, 360, 830, 760, color=AMBER, width=3, dashed=True)
    c.text(845, 690, "recorded directly\n(auto-approved unless compliance-scoped)",
           c.f_tiny, MUTED, anchor="la", spacing=4)

    # guardrail no -> engine
    c.arrow(980, y + 60, 1000, y + 60, color=LINE, label="no", label_dx=-8, label_dy=-18)

    # gate outcomes
    c.line(1340, 192, 1340, 410, color=AMBER, width=3)
    c.line(1340, 410, 1150, 410, color=AMBER, width=3)
    c.arrow(1150, 410, 1150, 430, color=AMBER, width=3)
    c.text(1258, 396, "review", c.f_tiny, MUTED, anchor="mm")
    c.arrow(1480, y + h, 1480, 430, color=GREEN, width=3, label="auto", label_dx=34)

    c.box(1000, 430, 300, 64, fill=AMBER_BG, outline=AMBER_LINE)
    c.text(1150, 448, "pending_review", c.f_small, AMBER, anchor="mm")
    c.text(1150, 472, "reason(s) recorded on the row", c.f_tiny, MUTED, anchor="mm")
    c.box(1330, 430, 300, 64, fill=GREEN_BG, outline=GREEN_LINE)
    c.text(1480, 448, "auto_approved", c.f_small, GREEN, anchor="mm")
    c.text(1480, 472, "final_r = AI value", c.f_tiny, MUTED, anchor="mm")

    c.arrow(1150, 494, 1150, 560, color=AMBER, width=3)
    c.box(1000, 560, 350, 130, fill=PURPLE_BG, outline=PURPLE_LINE)
    c.text(1020, 576, "6 · Human decision", c.f_head, PURPLE)
    c.wrapped(1020, 608, 310,
              "reviewer opens /review/{run_id}\napprove or override + comment + timestamp",
              c.f_small, SLATE, anchor="la", align="left", spacing=8)

    # gate reasons panel
    c.box(40, 290, 600, 350, fill="white", outline=GREY_LINE, dashed=True)
    c.text(60, 308, "Why a row is routed to a human", c.f_head, NAVY)
    reasons = [
        ("confidence", "below R_CONFIDENCE_THRESHOLD (0.8 default; .env ships 0.9)"),
        ("compliance", "any compliance_notes value"),
        ("verifier", "disagrees, or its own confidence is below 60%"),
        ("failure", "AI or verifier call raised → labelled fallback"),
        ("policy", "review-all mode for a pilot or audit run"),
    ]
    for i, (tag, text) in enumerate(reasons):
        yy = 346 + i * 48
        c.d.text((64 * S, yy * S), "•", font=c.f_body, fill=BLUE)
        c.text(78, yy - 4, tag, c.f_small, BLUE)
        c.text(78, yy + 13, text, c.f_tiny, MUTED)
    c.text(60, 606, "Every reason is stored on the row and shown on the review card.", c.f_tiny, MUTED)

    # persist
    c.arrow(1175, 690, 1175, 760, color=PURPLE, width=3)
    c.arrow(1480, 494, 1480, 760, color=GREEN, width=3)
    c.box(100, 760, 1500, 98, fill=AMBER_BG, outline=AMBER_LINE, width=3)
    c.text(850, 780, "7 · Persist · SQLite run store", c.f_head, AMBER, anchor="mm")
    c.text(850, 806, "runs · apps (AI value + final value) · review_reasons · audit rows · dependency edges",
           c.f_small, SLATE, anchor="mm")
    c.text(850, 830, "the AI recommendation is never overwritten — the override is stored beside it",
           c.f_tiny, MUTED, anchor="mm")

    outs = [
        (120, "Reviewed CSV", "decided rows only"),
        (560, "Dependency report", "sequence · blast radius"),
        (1000, "Graph HTML", "hubs · cycles · blockers"),
    ]
    for x, title, sub in outs:
        c.box(x, 900, 380, 90, fill=GREEN_BG, outline=GREEN_LINE)
        c.text(x + 190, 920, title, c.f_head, GREEN, anchor="mm")
        c.text(x + 190, 948, sub, c.f_small, MUTED, anchor="mm")
        c.arrow(x + 190, 858, x + 190, 900, color=GREEN, width=3, head=9)

    c.save("fig2_pipeline.png")


# --------------------------------------------------------------------------- #
# Figure 3 - Data model
# --------------------------------------------------------------------------- #

def table_box(c, x, y, w, title, rows, accent=BLUE, fill=BLUE_BG, line=BLUE_LINE):
    row_h = 26
    header_h = 38
    h = header_h + row_h * len(rows) + 12
    c.box(x, y, w, h, fill="white", outline=line, radius=12)
    c.box(x, y, w, header_h, fill=fill, outline=fill, radius=12)
    c.text(x + 16, y + 10, title, c.f_head, accent)
    for i, (name, kind) in enumerate(rows):
        yy = y + header_h + 8 + i * row_h
        c.text(x + 16, yy, name, c.f_small, SLATE)
        if kind:
            c.text(x + w - 16, yy, kind, c.f_tiny, MUTED, anchor="ra")
    return h


def figure_data_model():
    c = Canvas(1700, 800)
    c.text(50, 26, "Figure 3  ·  SQLite data model (one database per service)", c.f_title, NAVY)

    runs_h = table_box(c, 640, 80, 420, "runs", [
        ("run_id", "PK"),
        ("created_at", "text"),
        ("engine", "demo | live"),
        ("model", "text"),
        ("threshold", "real"),
        ("review_all", "0 | 1"),
        ("source", "text"),
        ("total", "int"),
    ], BLUE, BLUE_BG, BLUE_LINE)

    apps_h = table_box(c, 560, 380, 580, "apps", [
        ("run_id + app_id", "PK"),
        ("payload", "JSON inventory row"),
        ("ai_r · ai_confidence", "AI proposal"),
        ("ai_reasoning · ai_risks", "JSON"),
        ("verifier_agrees · verifier_r", "nullable"),
        ("verifier_confidence · concerns", "nullable / JSON"),
        ("final_r · status", "decision + state"),
        ("review_reasons · guardrail", "JSON / 0|1"),
        ("reviewer · comment · reviewed_at", "audit fields"),
    ], PURPLE, PURPLE_BG, PURPLE_LINE)

    table_box(c, 60, 400, 420, "audit", [
        ("id", "PK autoincrement"),
        ("run_id · app_id", "FK"),
        ("action", "approved | overridden"),
        ("actor", "reviewer"),
        ("comment", "text"),
        ("at", "UTC timestamp"),
    ], AMBER, AMBER_BG, AMBER_LINE)

    edges_h = table_box(c, 1200, 380, 450, "dependency_edges", [
        ("run_id", "PK part"),
        ("source_app_id · target_app_id", "PK part"),
        ("dependency_type", "PK part"),
        ("criticality · protocol", "text"),
        ("notes", "text"),
    ], GREEN, GREEN_BG, GREEN_LINE)

    table_box(c, 1200, 600, 450, "dependency_uploads", [
        ("run_id", "PK"),
        ("uploaded_at · source", "text"),
        ("stats", "JSON: accepted / ignored"),
    ], GREEN, GREEN_BG, GREEN_LINE)

    c.arrow(850, 80 + runs_h, 850, 380, color=LINE, width=3, label="1 : N", label_dx=26)
    c.arrow(560, 430, 480, 430, color=LINE, width=3, label="N : 1", label_dy=-16)
    c.arrow(1140, 430, 1200, 430, color=LINE, width=3, label="1 : N", label_dy=-16)

    # both dependency tables are keyed by run_id, so this is run-scoped rather than a tree edge
    c.line(1425, 380 + edges_h, 1425, 600, color=LINE, width=2, dashed=True)
    c.text(1438, 572, "same run_id", c.f_tiny, MUTED, anchor="la")

    c.text(60, 748, "Deletes cascade by run_id in application code; the audit table is append-only.",
           c.f_small, MUTED)
    c.text(620, 748, "One SQLite file per service instance (R_SERVICE_DB). Run a single worker.",
           c.f_small, MUTED)

    c.save("fig3_data_model.png")


if __name__ == "__main__":
    figure_architecture()
    figure_pipeline()
    figure_data_model()
