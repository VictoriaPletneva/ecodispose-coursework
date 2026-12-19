#!/usr/bin/env python3
"""Сборка пояснительной записки: DOCX (python-docx) и PDF (WeasyPrint).

Единый источник текста — docs/pz_text/*.md с маркерами [FIG], [TABLE], [FORMULA].
"""
from __future__ import annotations

import html
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
TEXT_DIR = ROOT / "docs" / "pz_text"
FIG_DIR = ROOT / "docs" / "figures"
SCREEN_DIR = ROOT / "docs" / "screens"
OUT_DOCX = ROOT / "docs" / "ПЗ_Система_планирования_утилизации.docx"
OUT_PDF = ROOT / "docs" / "ПЗ_Система_планирования_утилизации.pdf"

TITLE = "Система планирования утилизации вычислительного оборудования организации"


def parse_markdown() -> list[dict]:
    blocks: list[dict] = []
    files = sorted(TEXT_DIR.glob("*.md"))
    for path in files:
        lines = path.read_text(encoding="utf-8").splitlines()
        i = 0
        while i < len(lines):
            line = lines[i].rstrip()
            if not line.strip():
                i += 1
                continue
            if line.startswith("```"):
                code = []
                i += 1
                while i < len(lines) and not lines[i].startswith("```"):
                    code.append(lines[i])
                    i += 1
                blocks.append({"type": "code", "text": "\n".join(code)})
                i += 1
                continue
            if line.startswith("# "):
                blocks.append({"type": "h1", "text": line[2:].strip()})
            elif line.startswith("## "):
                blocks.append({"type": "h2", "text": line[3:].strip()})
            elif line.startswith("[FIG]"):
                name, caption, width = (line[5:].split("|") + ["", "15"])[:3]
                blocks.append({"type": "figure", "name": name.strip(),
                               "caption": caption.strip(), "width": float(width or 15)})
            elif line.startswith("[FORMULA]"):
                blocks.append({"type": "formula", "text": line[9:].strip()})
            elif line.startswith("[TABLE]"):
                caption = line[7:].strip()
                rows = []
                i += 1
                while i < len(lines) and lines[i].strip().startswith("|"):
                    raw = lines[i].strip().strip("|")
                    cells = [c.strip() for c in raw.split("|")]
                    if not all(re.fullmatch(r":?-{2,}:?", c) for c in cells):
                        rows.append(cells)
                    i += 1
                blocks.append({"type": "table", "caption": caption, "rows": rows})
                continue
            elif re.match(r"^\d+\.\s", line):
                blocks.append({"type": "p", "text": line.strip()})
                i += 1
                continue
            elif line.startswith("- "):
                items = []
                while i < len(lines) and lines[i].startswith("- "):
                    items.append(lines[i][2:].strip())
                    i += 1
                blocks.append({"type": "bullets", "items": items})
                continue
            else:
                para = [line.strip()]
                i += 1
                while (i < len(lines) and lines[i].strip() and
                       not lines[i].startswith(("# ", "## ", "[FIG]", "[TABLE]",
                                                "[FORMULA]", "- ", "```"))):
                    para.append(lines[i].strip())
                    i += 1
                blocks.append({"type": "p", "text": " ".join(para)})
                continue
            i += 1
    return blocks


def inline_runs(text: str) -> list[tuple[str, bool, bool]]:
    """Разбить текст на (фрагмент, жирный, код)."""
    out = []
    pattern = re.compile(r"(\*\*.+?\*\*|`[^`]+`)")
    pos = 0
    for match in pattern.finditer(text):
        if match.start() > pos:
            out.append((text[pos:match.start()], False, False))
        token = match.group(0)
        if token.startswith("**"):
            out.append((token[2:-2], True, False))
        else:
            out.append((token[1:-1], False, True))
        pos = match.end()
    if pos < len(text):
        out.append((text[pos:], False, False))
    return out or [(text, False, False)]


def html_inline(text: str) -> str:
    out = []
    for chunk, bold, code in inline_runs(text):
        value = html.escape(chunk)
        if code:
            value = f"<code>{value}</code>"
        if bold:
            value = f"<strong>{value}</strong>"
        out.append(value)
    return "".join(out)


def title_page_html() -> str:
    return f"""
<section class="title-page">
  <p class="tp-top">Федеральное государственное образовательное бюджетное учреждение<br>
  высшего образования<br>
  «Финансовый университет при Правительстве Российской Федерации»</p>
  <p class="tp-dept">Кафедра прикладной информатики</p>
  <p class="tp-kind">КУРСОВАЯ РАБОТА</p>
  <p class="tp-disc">по дисциплине «Экология данных»</p>
  <p class="tp-topic">на тему: «{html.escape(TITLE)}»</p>
  <div class="tp-author">
    <p>Выполнил(а):</p>
    <p>студент(ка) группы ИД23-2</p>
    <p>Плетнева Виктория Александровна</p>
    <p style="margin-top:8mm">Проверил(а):</p>
    <p>______________________</p>
  </div>
  <p class="tp-city">Москва<br>2026</p>
</section>"""


def toc_label(text: str) -> str:
    aliases = {
        "ГЛАВА 1. ТЕОРЕТИЧЕСКИЕ ОСНОВЫ ЭКОЛОГИИ ДАННЫХ И УТИЛИЗАЦИИ ВЫЧИСЛИТЕЛЬНОЙ ТЕХНИКИ":
            "ГЛАВА 1. ТЕОРЕТИЧЕСКИЕ ОСНОВЫ",
        "ГЛАВА 2. РАЗРАБОТКА СИСТЕМЫ ПЛАНИРОВАНИЯ УТИЛИЗАЦИИ":
            "ГЛАВА 2. РАЗРАБОТКА СИСТЕМЫ",
        "ПРИЛОЖЕНИЕ А. КЛЮЧЕВЫЕ ФРАГМЕНТЫ ИСХОДНОГО КОДА":
            "ПРИЛОЖЕНИЕ А",
    }
    return aliases.get(text, text)


def toc_html(toc: list[tuple[str, int, int]]) -> str:
    if not toc:
        data = [(lvl, t, "") for lvl, t in [(1 if b["type"] == "h1" else 2, b["text"])
                                            for b in BLOCKS if b["type"] in ("h1", "h2")]]
    else:
        data = [(lvl, toc_label(t), str(page) if page else "") for lvl, t, page in toc]
    rows = "".join(
        f'<tr class="lvl{lvl}"><td class="t">{html.escape(t)}</td><td class="p">{page}</td></tr>'
        for lvl, t, page in data)
    return (f'<section class="toc-page"><h1 class="toc-title">СОДЕРЖАНИЕ</h1>'
            f'<table class="toc-table">{rows}</table></section>')

def build_html(toc: list[tuple[str, int, int]]) -> str:
    parts = [title_page_html(), toc_html(toc)]
    for b in BLOCKS:
        if b["type"] == "h1":
            parts.append(f'<h1 class="chapter">{html_inline(b["text"])}</h1>')
        elif b["type"] == "h2":
            parts.append(f'<h2>{html_inline(b["text"])}</h2>')
        elif b["type"] == "p":
            cls = " class=\"source\"" if re.match(r"^\d+\.\s", b["text"]) else ""
            parts.append(f"<p{cls}>{html_inline(b['text'])}</p>")
        elif b["type"] == "bullets":
            parts.append("<ul>" + "".join(f"<li>{html_inline(x)}</li>" for x in b["items"]) + "</ul>")
        elif b["type"] == "formula":
            parts.append(f'<p class="formula">{html_inline(b["text"])}</p>')
        elif b["type"] == "code":
            parts.append(f"<pre><code>{html.escape(b['text'])}</code></pre>")
        elif b["type"] == "table":
            head = "".join(f"<th>{html_inline(c)}</th>" for c in b["rows"][0])
            body = "".join("<tr>" + "".join(f"<td>{html_inline(c)}</td>" for c in row) + "</tr>"
                           for row in b["rows"][1:])
            parts.append(f'<div class="table-block"><p class="caption">{html_inline(b["caption"])}</p>'
                         f"<table><thead><tr>{head}</tr></thead><tbody>{body}</tbody></table></div>")
        elif b["type"] == "figure":
            path = (FIG_DIR / b["name"]) if not b["name"].startswith("crop/") else (SCREEN_DIR / b["name"])
            parts.append(f'<div class="figure"><img src="file://{path}" style="width:{b["width"]}cm">'
                         f'<p class="caption">{html_inline(b["caption"])}</p></div>')
    css = """
    @font-face { font-family: 'Times New Roman'; src: url('file:///home/vpletnevaa/coursework_utilization/docs/fonts/times.ttf'); font-weight: normal; font-style: normal; }
    @font-face { font-family: 'Times New Roman'; src: url('file:///home/vpletnevaa/coursework_utilization/docs/fonts/timesbd.ttf'); font-weight: bold; font-style: normal; }
    @font-face { font-family: 'Times New Roman'; src: url('file:///home/vpletnevaa/coursework_utilization/docs/fonts/timesi.ttf'); font-weight: normal; font-style: italic; }
    @font-face { font-family: 'Times New Roman'; src: url('file:///home/vpletnevaa/coursework_utilization/docs/fonts/timesbi.ttf'); font-weight: bold; font-style: italic; }
    @page { size: A4; margin: 20mm 15mm 20mm 30mm;
            @bottom-center { content: counter(page); font-family: 'Times New Roman', serif; font-size: 12pt; } }
    @page:first { @bottom-center { content: none; } }
    body { font-family: 'Times New Roman', 'Liberation Serif', 'DejaVu Serif', serif;
           font-size: 14pt; line-height: 1.5; color: #000; text-align: justify; }
    p { margin: 0; text-indent: 1.25cm; orphans: 2; widows: 2; }
    h1.chapter { page-break-before: always; font-size: 16pt; font-weight: bold;
                 text-align: center; text-indent: 0; margin: 0 0 14pt; text-transform: uppercase; }
    h2 { font-size: 14pt; font-weight: bold; text-indent: 1.25cm; margin: 14pt 0 8pt; page-break-after: avoid; }
    ul { margin: 0 0 0 1.25cm; padding-left: 18px; }
    li { margin-bottom: 3pt; text-align: justify; }
    .title-page { text-align: center; page-break-after: always; }
    .title-page p { text-indent: 0; text-align: center; }
    .tp-top { font-size: 13pt; line-height: 1.35; margin-top: 10mm; }
    .tp-dept { margin-top: 14mm; font-size: 14pt; }
    .tp-kind { margin-top: 30mm; font-size: 20pt; font-weight: bold; letter-spacing: 1px; }
    .tp-disc { margin-top: 6mm; font-size: 14pt; }
    .tp-topic { margin: 12mm 12mm 0; font-size: 16pt; font-weight: bold; line-height: 1.4; }
    .tp-author { margin: 23mm 12mm 0 72mm; text-align: left; }
    .tp-author p { text-align: left; margin: 0 0 3mm; font-size: 13pt; text-indent: 0; }
    .tp-city { margin-top: 25mm; font-size: 13pt; }
    .toc-page { page-break-after: always; }
    .toc-title { font-size: 16pt; text-align: center; margin: 0 0 16pt; text-indent: 0; }
    .toc-table { width: 100%; border: 0; font-size: 12.5pt; line-height: 1.35; }
    .toc-table td { border: 0; padding: 1.5pt 0; vertical-align: bottom; }
    .toc-table td.p { width: 12mm; text-align: right; }
    .toc-table tr.lvl2 td.t { padding-left: 8mm; font-size: 12pt; }
    .figure { text-align: center; page-break-inside: avoid; margin: 12pt 0 10pt; }
    .figure img { max-width: 100%; }
    .caption { text-align: center; text-indent: 0; font-size: 12pt; margin-top: 4pt; }
    .table-block { page-break-inside: avoid; margin: 12pt 0; }
    table { width: 100%; border-collapse: collapse; font-size: 11pt; line-height: 1.25; }
    th, td { border: 1px solid #666; padding: 3pt 4pt; vertical-align: top; text-align: left; }
    th { background: #ece7da; font-weight: bold; }
    .formula { text-indent: 0; text-align: center; font-style: italic; margin: 8pt 0; }
    pre { font-family: 'Courier New', monospace; font-size: 7.2pt; line-height: 1.12;
          white-space: pre-wrap; background: #f5f3ec; border: 1px solid #ddd; padding: 6pt;
          text-align: left; page-break-inside: avoid; margin: 8pt 0; }
    code { font-family: 'Courier New', monospace; font-size: 11pt; }
    p.source { text-indent: 0; padding-left: 1.25cm; text-indent: -1.25cm; font-size: 12.5pt; }
    """
    return f"<html><head><meta charset='utf-8'><style>{css}</style></head><body>{''.join(parts)}</body></html>"


# ------------------------------- DOCX ---------------------------------
def setup_docx():
    from docx import Document
    from docx.enum.section import WD_SECTION
    from docx.enum.text import WD_ALIGN_PARAGRAPH, WD_LINE_SPACING
    from docx.oxml import OxmlElement
    from docx.oxml.ns import qn
    from docx.shared import Cm, Pt

    doc = Document()
    section = doc.sections[0]
    section.page_width, section.page_height = Cm(21), Cm(29.7)
    section.left_margin, section.right_margin = Cm(3), Cm(1.5)
    section.top_margin, section.bottom_margin = Cm(2), Cm(2)
    section.different_first_page_header_footer = True

    style = doc.styles["Normal"]
    style.font.name = "Times New Roman"
    style.font.size = Pt(14)
    style._element.rPr.rFonts.set(qn("w:eastAsia"), "Times New Roman")
    pf = style.paragraph_format
    pf.line_spacing_rule = WD_LINE_SPACING.ONE_POINT_FIVE
    pf.first_line_indent = Cm(1.25)
    pf.alignment = WD_ALIGN_PARAGRAPH.JUSTIFY
    pf.space_after = Pt(0)
    pf.space_before = Pt(0)

    for name, size in (("Heading 1", 16), ("Heading 2", 14)):
        hs = doc.styles[name]
        hs.font.name = "Times New Roman"
        hs.font.size = Pt(size)
        hs.font.bold = True
        hs.font.color.rgb = None
        hs.paragraph_format.first_line_indent = Cm(0 if name == "Heading 1" else 1.25)
        hs.paragraph_format.alignment = WD_ALIGN_PARAGRAPH.CENTER if name == "Heading 1" else WD_ALIGN_PARAGRAPH.LEFT
        hs.paragraph_format.space_before = Pt(12)
        hs.paragraph_format.space_after = Pt(6)
        hs.paragraph_format.keep_with_next = True

    # Номер страницы в нижнем колонтитуле, кроме титульного листа.
    footer = section.footer
    p = footer.paragraphs[0]
    p.alignment = WD_ALIGN_PARAGRAPH.CENTER
    run = p.add_run()
    fld_begin = OxmlElement("w:fldChar"); fld_begin.set(qn("w:fldCharType"), "begin")
    instr = OxmlElement("w:instrText"); instr.set(qn("xml:space"), "preserve"); instr.text = " PAGE "
    fld_end = OxmlElement("w:fldChar"); fld_end.set(qn("w:fldCharType"), "end")
    run._r.append(fld_begin); run._r.append(instr); run._r.append(fld_end)
    run.font.name = "Times New Roman"; run.font.size = Pt(12)
    return doc


def add_para(doc, text="", *, bold=False, center=False, indent=True, size=14,
             italic=False, code=False, no_space=False, keep=False):
    from docx.enum.text import WD_ALIGN_PARAGRAPH
    from docx.shared import Cm, Pt
    p = doc.add_paragraph()
    pf = p.paragraph_format
    pf.first_line_indent = Cm(1.25 if indent else 0)
    pf.alignment = WD_ALIGN_PARAGRAPH.CENTER if center else WD_ALIGN_PARAGRAPH.JUSTIFY
    pf.line_spacing = 1.5
    pf.space_after = Pt(0)
    pf.space_before = Pt(0)
    if no_space:
        pf.line_spacing = 1.0
    if keep:
        pf.keep_together = True
    if bold:
        text = f"**{text}**"
    for chunk, is_bold, is_code in inline_runs(text):
        run = p.add_run(chunk)
        run.bold = bold or is_bold
        run.italic = italic
        run.font.name = "Courier New" if (code or is_code) else "Times New Roman"
        run.font.size = Pt(10 if (code or is_code) else size)
    return p


def shade(paragraph, color="F5F3EC"):
    from docx.oxml import OxmlElement
    from docx.oxml.ns import qn
    pPr = paragraph._p.get_or_add_pPr()
    shd = OxmlElement("w:shd")
    shd.set(qn("w:val"), "clear"); shd.set(qn("w:color"), "auto"); shd.set(qn("w:fill"), color)
    pPr.append(shd)


def title_page_docx(doc):
    from docx.enum.text import WD_ALIGN_PARAGRAPH
    from docx.shared import Cm, Pt
    add_para(doc, "Федеральное государственное образовательное бюджетное учреждение",
             center=True, indent=False, size=13)
    add_para(doc, "высшего образования", center=True, indent=False, size=13)
    add_para(doc, "«Финансовый университет при Правительстве Российской Федерации»",
             center=True, indent=False, size=13)
    for _ in range(2):
        add_para(doc, "", center=True, indent=False)
    add_para(doc, "Кафедра прикладной информатики", center=True, indent=False)
    for _ in range(4):
        add_para(doc, "", center=True, indent=False)
    add_para(doc, "КУРСОВАЯ РАБОТА", bold=True, center=True, indent=False, size=20)
    add_para(doc, "по дисциплине «Экология данных»", center=True, indent=False)
    add_para(doc, f"на тему: «{TITLE}»", bold=True, center=True, indent=False, size=16)
    for _ in range(5):
        add_para(doc, "", center=True, indent=False)
    for line in ("Выполнил(а):", "студент(ка) группы ИД23-2", "Плетнева Виктория Александровна",
                 "", "Проверил(а):", "______________________"):
        p = add_para(doc, line, indent=False, size=13)
        p.paragraph_format.left_indent = Cm(7.2)
        p.paragraph_format.alignment = WD_ALIGN_PARAGRAPH.LEFT
    for _ in range(4):
        add_para(doc, "", center=True, indent=False)
    add_para(doc, "Москва", center=True, indent=False, size=13)
    add_para(doc, "2026", center=True, indent=False, size=13)
    doc.add_page_break()


def toc_docx(doc, toc):
    from docx.enum.text import WD_ALIGN_PARAGRAPH, WD_TAB_ALIGNMENT, WD_TAB_LEADER
    from docx.shared import Cm, Pt
    p = add_para(doc, "СОДЕРЖАНИЕ", bold=True, center=True, indent=False, size=16)
    p.paragraph_format.space_after = Pt(12)
    for level, text, page in toc:
        p = doc.add_paragraph()
        pf = p.paragraph_format
        pf.first_line_indent = Cm(0)
        pf.left_indent = Cm(0.8 if level == 2 else 0)
        pf.line_spacing = 1.15
        pf.space_after = Pt(2)
        pf.tab_stops.add_tab_stop(Cm(16.4), WD_TAB_ALIGNMENT.RIGHT, WD_TAB_LEADER.DOTS)
        run = p.add_run(toc_label(text))
        run.font.name = "Times New Roman"; run.font.size = Pt(12 if level == 2 else 12.5)
        p.add_run("\t")
        run2 = p.add_run(str(page))
        run2.font.name = "Times New Roman"; run2.font.size = Pt(12)
    doc.add_page_break()


def add_table_docx(doc, caption, rows):
    from docx.enum.table import WD_TABLE_ALIGNMENT
    from docx.enum.text import WD_ALIGN_PARAGRAPH
    from docx.oxml import OxmlElement
    from docx.oxml.ns import qn
    from docx.shared import Cm, Pt
    cap = add_para(doc, caption, center=False, indent=False, size=12)
    cap.paragraph_format.keep_with_next = True
    cap.paragraph_format.space_before = Pt(6)
    table = doc.add_table(rows=len(rows), cols=len(rows[0]))
    table.style = "Table Grid"
    table.alignment = WD_TABLE_ALIGNMENT.CENTER
    for i, row in enumerate(rows):
        for j, value in enumerate(row):
            cell = table.cell(i, j)
            cell.text = ""
            p = cell.paragraphs[0]
            p.paragraph_format.first_line_indent = Cm(0)
            p.paragraph_format.line_spacing = 1.0
            p.paragraph_format.space_after = Pt(0)
            for chunk, bold, code in inline_runs(value):
                run = p.add_run(chunk)
                run.font.name = "Courier New" if code else "Times New Roman"
                run.font.size = Pt(9 if code else 10.5)
                run.bold = bold or i == 0
            if i == 0:
                tcPr = cell._tc.get_or_add_tcPr()
                shd = OxmlElement("w:shd")
                shd.set(qn("w:val"), "clear"); shd.set(qn("w:fill"), "ECE7DA")
                tcPr.append(shd)
    doc.add_paragraph().paragraph_format.space_after = Pt(2)


def code_docx(doc, text):
    from docx.shared import Cm, Pt
    for line in text.splitlines() or [""]:
        p = doc.add_paragraph()
        pf = p.paragraph_format
        pf.first_line_indent = Cm(0)
        pf.left_indent = Cm(0)
        pf.line_spacing = 1.0
        pf.space_after = Pt(0)
        pf.keep_together = True
        run = p.add_run(line if line else " ")
        run.font.name = "Courier New"; run.font.size = Pt(7.5)
        shade(p)
    doc.add_paragraph().paragraph_format.space_after = Pt(0)


def build_docx(toc):
    from docx.enum.text import WD_ALIGN_PARAGRAPH
    from docx.shared import Cm, Pt
    doc = setup_docx()
    title_page_docx(doc)
    toc_docx(doc, toc)
    for b in BLOCKS:
        if b["type"] == "h1":
            p = doc.add_paragraph(style="Heading 1")
            p.paragraph_format.page_break_before = True
            run = p.add_run(b["text"].upper())
            run.font.name = "Times New Roman"; run.font.size = Pt(16); run.bold = True
            p.paragraph_format.first_line_indent = Cm(0)
            p.paragraph_format.alignment = WD_ALIGN_PARAGRAPH.CENTER
        elif b["type"] == "h2":
            p = doc.add_paragraph(style="Heading 2")
            run = p.add_run(b["text"])
            run.font.name = "Times New Roman"; run.font.size = Pt(14); run.bold = True
            p.paragraph_format.first_line_indent = Cm(1.25)
        elif b["type"] == "p":
            if re.match(r"^\d+\.\s", b["text"]):
                p = add_para(doc, b["text"], indent=False, size=12.5)
                p.paragraph_format.left_indent = Cm(1.25)
                p.paragraph_format.first_line_indent = Cm(-1.25)
                p.paragraph_format.line_spacing = 1.15
            else:
                add_para(doc, b["text"])
        elif b["type"] == "bullets":
            for item in b["items"]:
                p = add_para(doc, "• " + item, indent=False)
                p.paragraph_format.left_indent = Cm(1.25)
                p.paragraph_format.first_line_indent = Cm(-0.3)
        elif b["type"] == "formula":
            add_para(doc, b["text"], center=True, indent=False, italic=True)
        elif b["type"] == "table":
            add_table_docx(doc, b["caption"], b["rows"])
        elif b["type"] == "figure":
            path = (FIG_DIR / b["name"]) if not b["name"].startswith("crop/") else (SCREEN_DIR / b["name"])
            p = doc.add_paragraph()
            p.alignment = WD_ALIGN_PARAGRAPH.CENTER
            p.paragraph_format.first_line_indent = Cm(0)
            p.paragraph_format.space_before = Pt(6)
            p.add_run().add_picture(str(path), width=Cm(b["width"]))
            add_para(doc, b["caption"], center=True, indent=False, size=12)
        elif b["type"] == "code":
            code_docx(doc, b["text"])
    doc.save(OUT_DOCX)


# ------------------------------- PDF ----------------------------------
def render_pdf(toc):
    try:
        from weasyprint import HTML
    except ImportError:
        print("WeasyPrint недоступен; PDF не создан", file=sys.stderr)
        return []
    HTML(string=build_html(toc), base_url=str(ROOT)).write_pdf(str(OUT_PDF))
    try:
        import pymupdf
        doc = pymupdf.open(OUT_PDF)
        outline = doc.get_toc()
        pages = doc.page_count
        doc.close()
        return outline, pages
    except Exception as exc:  # pragma: no cover
        print("Не удалось прочитать PDF:", exc, file=sys.stderr)
        return [], 0


BLOCKS: list[dict] = []


def main() -> int:
    global BLOCKS
    BLOCKS = parse_markdown()
    headings = [(1 if b["type"] == "h1" else 2, b["text"]) for b in BLOCKS if b["type"] in ("h1", "h2")]
    placeholder = [(lvl, text, 0) for lvl, text in headings]
    outline, pages = render_pdf(placeholder)
    mapping = {}
    for level, title, page in outline:
        mapping.setdefault(title.strip().upper(), page)
    toc = [(lvl, text, mapping.get(text.strip().upper(), 0)) for lvl, text in headings]
    outline2, pages2 = render_pdf(toc)
    if outline2:
        mapping2 = {t.strip().upper(): p for _, t, p in outline2}
        toc = [(lvl, text, mapping2.get(text.strip().upper(), page)) for lvl, text, page in toc]
        render_pdf(toc)
    build_docx(toc)
    print(f"DOCX: {OUT_DOCX}")
    print(f"PDF:  {OUT_PDF} ({pages2 or pages} стр.)")
    print(f"Заголовков в оглавлении: {len(toc)}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
