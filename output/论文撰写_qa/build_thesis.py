from pathlib import Path
from datetime import datetime
import math

from docx import Document
from docx.enum.section import WD_SECTION
from docx.enum.table import WD_CELL_VERTICAL_ALIGNMENT, WD_TABLE_ALIGNMENT
from docx.enum.text import WD_ALIGN_PARAGRAPH, WD_BREAK, WD_LINE_SPACING
from docx.oxml import OxmlElement
from docx.oxml.ns import qn
from docx.shared import Cm, Inches, Pt, RGBColor
from openpyxl import load_workbook
from PIL import Image, ImageDraw, ImageFont


ROOT = Path(r"E:\python\空铁竞争")
QA_DIR = ROOT / "output" / "论文撰写_qa"
OUT = ROOT / "空铁竞争背景下旅客出行方式选择模型构建、校准与实证分析_论文初稿.docx"
ROUTE_IMG = QA_DIR / "技术路线图.png"

MODEL_FILE = ROOT / "模型参数表.xlsx"
CAL_FILE = ROOT / "4月RP校准基准表.xlsx"
PRED_FILE = ROOT / "6月预测结果表.xlsx"
EMP_FILE = ROOT / "论文实证分析结果.xlsx"

IMG_SAMPLE = ROOT / "output" / "人物画像分析" / "样本结构柱状图.png"
IMG_PERSONA = ROOT / "output" / "人物画像分析" / "五类画像占比图.png"
IMG_PERSONA_OD = ROOT / "output" / "人物画像分析" / "画像OD飞机选择率对比图.png"
IMG_INCOME_PURPOSE = ROOT / "output" / "人物画像分析" / "收入目的与飞机选择率图.png"
IMG_PRICE = ROOT / "output" / "票价波动图" / "各出发日_飞机普通均价变化.png"


# narrative_proposal preset with a named academic_chinese_A4 override.
TOKENS = {
    "page_width_cm": 21.0,
    "page_height_cm": 29.7,
    "margin_top_cm": 2.54,
    "margin_bottom_cm": 2.54,
    "margin_left_cm": 3.0,
    "margin_right_cm": 2.5,
    "header_cm": 1.25,
    "footer_cm": 1.25,
    "content_width_dxa": 8788,
    "table_indent_dxa": 120,
    "font_cn": "宋体",
    "font_latin": "Times New Roman",
    "body_size": 11,
    "body_after": 6,
    "heading_blue": "1F4D78",
    "heading_dark": "17365D",
    "muted": "666666",
    "table_header": "E8EEF5",
    "table_alt": "F7F9FB",
    "callout": "F4F6F9",
}


def rgb(hex_value):
    return RGBColor.from_string(hex_value)


def set_run_font(run, size=None, bold=None, color=None, italic=None, cn_font=None):
    cn_font = cn_font or TOKENS["font_cn"]
    run.font.name = TOKENS["font_latin"]
    run._element.get_or_add_rPr().rFonts.set(qn("w:ascii"), TOKENS["font_latin"])
    run._element.get_or_add_rPr().rFonts.set(qn("w:hAnsi"), TOKENS["font_latin"])
    run._element.get_or_add_rPr().rFonts.set(qn("w:eastAsia"), cn_font)
    if size is not None:
        run.font.size = Pt(size)
    if bold is not None:
        run.bold = bold
    if italic is not None:
        run.italic = italic
    if color is not None:
        run.font.color.rgb = rgb(color)


def set_cell_shading(cell, fill):
    tc_pr = cell._tc.get_or_add_tcPr()
    shd = tc_pr.find(qn("w:shd"))
    if shd is None:
        shd = OxmlElement("w:shd")
        tc_pr.append(shd)
    shd.set(qn("w:fill"), fill)


def set_cell_margins(cell, top=90, start=120, bottom=90, end=120):
    tc = cell._tc
    tc_pr = tc.get_or_add_tcPr()
    tc_mar = tc_pr.first_child_found_in("w:tcMar")
    if tc_mar is None:
        tc_mar = OxmlElement("w:tcMar")
        tc_pr.append(tc_mar)
    for name, value in (("top", top), ("start", start), ("bottom", bottom), ("end", end)):
        node = tc_mar.find(qn(f"w:{name}"))
        if node is None:
            node = OxmlElement(f"w:{name}")
            tc_mar.append(node)
        node.set(qn("w:w"), str(value))
        node.set(qn("w:type"), "dxa")


def set_repeat_table_header(row):
    tr_pr = row._tr.get_or_add_trPr()
    tbl_header = OxmlElement("w:tblHeader")
    tbl_header.set(qn("w:val"), "true")
    tr_pr.append(tbl_header)


def set_table_geometry(table, widths_dxa, indent_dxa=120):
    total = sum(widths_dxa)
    table.autofit = False
    table.alignment = WD_TABLE_ALIGNMENT.LEFT
    tbl_pr = table._tbl.tblPr
    tbl_w = tbl_pr.find(qn("w:tblW"))
    if tbl_w is None:
        tbl_w = OxmlElement("w:tblW")
        tbl_pr.append(tbl_w)
    tbl_w.set(qn("w:w"), str(total))
    tbl_w.set(qn("w:type"), "dxa")
    tbl_ind = tbl_pr.find(qn("w:tblInd"))
    if tbl_ind is None:
        tbl_ind = OxmlElement("w:tblInd")
        tbl_pr.append(tbl_ind)
    tbl_ind.set(qn("w:w"), str(indent_dxa))
    tbl_ind.set(qn("w:type"), "dxa")
    grid = table._tbl.tblGrid
    for child in list(grid):
        grid.remove(child)
    for width in widths_dxa:
        grid_col = OxmlElement("w:gridCol")
        grid_col.set(qn("w:w"), str(width))
        grid.append(grid_col)
    for row in table.rows:
        for index, cell in enumerate(row.cells):
            width = widths_dxa[min(index, len(widths_dxa) - 1)]
            tc_pr = cell._tc.get_or_add_tcPr()
            tc_w = tc_pr.find(qn("w:tcW"))
            if tc_w is None:
                tc_w = OxmlElement("w:tcW")
                tc_pr.append(tc_w)
            tc_w.set(qn("w:w"), str(width))
            tc_w.set(qn("w:type"), "dxa")
            set_cell_margins(cell)


def set_table_borders(table, color="B8C4D1", size="6"):
    tbl_pr = table._tbl.tblPr
    borders = tbl_pr.find(qn("w:tblBorders"))
    if borders is None:
        borders = OxmlElement("w:tblBorders")
        tbl_pr.append(borders)
    for edge in ("top", "left", "bottom", "right", "insideH", "insideV"):
        node = borders.find(qn(f"w:{edge}"))
        if node is None:
            node = OxmlElement(f"w:{edge}")
            borders.append(node)
        node.set(qn("w:val"), "single")
        node.set(qn("w:sz"), size)
        node.set(qn("w:color"), color)


def configure_styles(doc):
    normal = doc.styles["Normal"]
    normal.font.name = TOKENS["font_latin"]
    normal._element.rPr.rFonts.set(qn("w:ascii"), TOKENS["font_latin"])
    normal._element.rPr.rFonts.set(qn("w:hAnsi"), TOKENS["font_latin"])
    normal._element.rPr.rFonts.set(qn("w:eastAsia"), TOKENS["font_cn"])
    normal.font.size = Pt(TOKENS["body_size"])
    normal.paragraph_format.alignment = WD_ALIGN_PARAGRAPH.JUSTIFY
    normal.paragraph_format.first_line_indent = Cm(0.74)
    normal.paragraph_format.space_before = Pt(0)
    normal.paragraph_format.space_after = Pt(TOKENS["body_after"])
    normal.paragraph_format.line_spacing = 1.5

    for name, size, color, before, after in (
        ("Title", 22, TOKENS["heading_dark"], 0, 16),
        ("Subtitle", 13, TOKENS["muted"], 0, 8),
        ("Heading 1", 17, TOKENS["heading_dark"], 18, 10),
        ("Heading 2", 14, TOKENS["heading_blue"], 12, 6),
        ("Heading 3", 12, "333333", 8, 4),
    ):
        style = doc.styles[name]
        style.font.name = TOKENS["font_latin"]
        style._element.rPr.rFonts.set(qn("w:ascii"), TOKENS["font_latin"])
        style._element.rPr.rFonts.set(qn("w:hAnsi"), TOKENS["font_latin"])
        style._element.rPr.rFonts.set(qn("w:eastAsia"), "微软雅黑")
        style.font.size = Pt(size)
        style.font.bold = name != "Subtitle"
        style.font.color.rgb = rgb(color)
        style.paragraph_format.space_before = Pt(before)
        style.paragraph_format.space_after = Pt(after)
        style.paragraph_format.keep_with_next = True
        style.paragraph_format.first_line_indent = Pt(0)
        style.paragraph_format.line_spacing = 1.15

    caption = doc.styles["Caption"]
    caption.font.name = TOKENS["font_latin"]
    caption._element.rPr.rFonts.set(qn("w:eastAsia"), TOKENS["font_cn"])
    caption.font.size = Pt(9.5)
    caption.font.color.rgb = rgb("444444")
    caption.paragraph_format.alignment = WD_ALIGN_PARAGRAPH.CENTER
    caption.paragraph_format.space_before = Pt(4)
    caption.paragraph_format.space_after = Pt(6)
    caption.paragraph_format.keep_with_next = True


def configure_section(section):
    section.page_width = Cm(TOKENS["page_width_cm"])
    section.page_height = Cm(TOKENS["page_height_cm"])
    section.top_margin = Cm(TOKENS["margin_top_cm"])
    section.bottom_margin = Cm(TOKENS["margin_bottom_cm"])
    section.left_margin = Cm(TOKENS["margin_left_cm"])
    section.right_margin = Cm(TOKENS["margin_right_cm"])
    section.header_distance = Cm(TOKENS["header_cm"])
    section.footer_distance = Cm(TOKENS["footer_cm"])


def add_field(paragraph, instruction, display=""):
    begin = OxmlElement("w:fldChar")
    begin.set(qn("w:fldCharType"), "begin")
    instr = OxmlElement("w:instrText")
    instr.set(qn("xml:space"), "preserve")
    instr.text = instruction
    separate = OxmlElement("w:fldChar")
    separate.set(qn("w:fldCharType"), "separate")
    text = OxmlElement("w:t")
    text.text = display
    end = OxmlElement("w:fldChar")
    end.set(qn("w:fldCharType"), "end")
    run = paragraph.add_run()
    run._r.append(begin)
    run._r.append(instr)
    run._r.append(separate)
    run._r.append(text)
    run._r.append(end)


def configure_header_footer(section):
    section.different_first_page_header_footer = True
    header = section.header
    p = header.paragraphs[0]
    p.alignment = WD_ALIGN_PARAGRAPH.CENTER
    p.paragraph_format.space_after = Pt(0)
    run = p.add_run("空铁竞争背景下旅客出行方式选择模型构建、校准与实证分析")
    set_run_font(run, size=8.5, color=TOKENS["muted"], cn_font="微软雅黑")
    footer = section.footer
    p = footer.paragraphs[0]
    p.alignment = WD_ALIGN_PARAGRAPH.CENTER
    p.paragraph_format.space_after = Pt(0)
    run = p.add_run("— ")
    set_run_font(run, size=9, color=TOKENS["muted"])
    add_field(p, "PAGE", "1")
    run = p.add_run(" —")
    set_run_font(run, size=9, color=TOKENS["muted"])


def set_update_fields(doc, enabled=False):
    settings = doc.settings._element
    update = settings.find(qn("w:updateFields"))
    if update is None:
        update = OxmlElement("w:updateFields")
        settings.append(update)
    update.set(qn("w:val"), "true" if enabled else "false")


def add_body(doc, text, bold_prefix=None):
    p = doc.add_paragraph()
    if bold_prefix and text.startswith(bold_prefix):
        r1 = p.add_run(bold_prefix)
        set_run_font(r1, size=TOKENS["body_size"], bold=True)
        r2 = p.add_run(text[len(bold_prefix):])
        set_run_font(r2, size=TOKENS["body_size"])
    else:
        run = p.add_run(text)
        set_run_font(run, size=TOKENS["body_size"])
    return p


def add_lead(doc, text):
    p = doc.add_paragraph()
    p.paragraph_format.first_line_indent = Pt(0)
    p.paragraph_format.left_indent = Cm(0.3)
    p.paragraph_format.right_indent = Cm(0.3)
    p.paragraph_format.space_before = Pt(4)
    p.paragraph_format.space_after = Pt(8)
    p.paragraph_format.line_spacing = 1.35
    run = p.add_run(text)
    set_run_font(run, size=11, bold=True, color=TOKENS["heading_dark"], cn_font="微软雅黑")
    p_pr = p._p.get_or_add_pPr()
    shd = OxmlElement("w:shd")
    shd.set(qn("w:fill"), TOKENS["callout"])
    p_pr.append(shd)
    return p


def add_equation(doc, text, note=None):
    p = doc.add_paragraph()
    p.alignment = WD_ALIGN_PARAGRAPH.CENTER
    p.paragraph_format.first_line_indent = Pt(0)
    p.paragraph_format.space_before = Pt(6)
    p.paragraph_format.space_after = Pt(3 if note else 8)
    run = p.add_run(text)
    set_run_font(run, size=11.5, italic=True, color="1F1F1F")
    if note:
        n = doc.add_paragraph()
        n.alignment = WD_ALIGN_PARAGRAPH.CENTER
        n.paragraph_format.first_line_indent = Pt(0)
        n.paragraph_format.space_after = Pt(8)
        r = n.add_run(note)
        set_run_font(r, size=9.5, color=TOKENS["muted"])


def add_chapter(doc, title):
    p = doc.add_paragraph(style="Heading 1")
    p.paragraph_format.page_break_before = True
    p.alignment = WD_ALIGN_PARAGRAPH.CENTER
    run = p.add_run(title)
    set_run_font(run, size=17, bold=True, color=TOKENS["heading_dark"], cn_font="微软雅黑")
    return p


def add_heading(doc, title, level=2):
    p = doc.add_paragraph(style=f"Heading {level}")
    run = p.add_run(title)
    if level == 2:
        set_run_font(run, size=14, bold=True, color=TOKENS["heading_blue"], cn_font="微软雅黑")
    else:
        set_run_font(run, size=12, bold=True, color="333333", cn_font="微软雅黑")
    return p


def add_caption(doc, text):
    p = doc.add_paragraph(style="Caption")
    run = p.add_run(text)
    set_run_font(run, size=9.5, color="444444")
    return p


def add_source(doc, text):
    p = doc.add_paragraph()
    p.paragraph_format.first_line_indent = Pt(0)
    p.paragraph_format.space_before = Pt(4)
    p.paragraph_format.space_after = Pt(4)
    run = p.add_run(f"资料来源：{text}")
    set_run_font(run, size=8.5, color=TOKENS["muted"])
    return p


def add_picture(doc, path, caption, width_cm=15.2, source=None):
    p = doc.add_paragraph()
    p.alignment = WD_ALIGN_PARAGRAPH.CENTER
    p.paragraph_format.first_line_indent = Pt(0)
    p.paragraph_format.keep_with_next = True
    shape = p.add_run().add_picture(str(path), width=Cm(width_cm))
    shape._inline.docPr.set("descr", caption)
    shape._inline.docPr.set("title", caption)
    add_caption(doc, caption)
    if source:
        add_source(doc, source)


def add_table(doc, headers, rows, widths, caption=None, source=None, font_size=9.2, alignments=None):
    if caption:
        add_caption(doc, caption)
    table = doc.add_table(rows=1, cols=len(headers))
    table.style = "Table Grid"
    set_table_geometry(table, widths, TOKENS["table_indent_dxa"])
    set_table_borders(table)
    hdr = table.rows[0]
    set_repeat_table_header(hdr)
    for i, header in enumerate(headers):
        cell = hdr.cells[i]
        set_cell_shading(cell, TOKENS["table_header"])
        cell.vertical_alignment = WD_CELL_VERTICAL_ALIGNMENT.CENTER
        p = cell.paragraphs[0]
        p.alignment = WD_ALIGN_PARAGRAPH.CENTER
        p.paragraph_format.first_line_indent = Pt(0)
        p.paragraph_format.space_after = Pt(0)
        r = p.add_run(str(header))
        set_run_font(r, size=font_size, bold=True, color=TOKENS["heading_dark"], cn_font="微软雅黑")
    for row_index, values in enumerate(rows):
        cells = table.add_row().cells
        for i, value in enumerate(values):
            cell = cells[i]
            if row_index % 2 == 1:
                set_cell_shading(cell, TOKENS["table_alt"])
            cell.vertical_alignment = WD_CELL_VERTICAL_ALIGNMENT.CENTER
            p = cell.paragraphs[0]
            p.paragraph_format.first_line_indent = Pt(0)
            p.paragraph_format.space_after = Pt(0)
            p.paragraph_format.line_spacing = 1.15
            if alignments:
                p.alignment = alignments[i]
            elif isinstance(value, (int, float)) or (isinstance(value, str) and len(value) < 14):
                p.alignment = WD_ALIGN_PARAGRAPH.CENTER
            else:
                p.alignment = WD_ALIGN_PARAGRAPH.LEFT
            r = p.add_run(str(value))
            set_run_font(r, size=font_size)
        set_table_geometry(table, widths, TOKENS["table_indent_dxa"])
    if source:
        add_source(doc, source)
    spacer = doc.add_paragraph()
    spacer.paragraph_format.space_after = Pt(2)
    return table


def make_route_image():
    QA_DIR.mkdir(parents=True, exist_ok=True)
    width, height = 1900, 920
    img = Image.new("RGB", (width, height), "white")
    draw = ImageDraw.Draw(img)
    font_path = r"C:\Windows\Fonts\msyh.ttc"
    bold_path = r"C:\Windows\Fonts\msyhbd.ttc"
    font = ImageFont.truetype(font_path, 34)
    small = ImageFont.truetype(font_path, 27)
    bold = ImageFont.truetype(bold_path, 38)
    colors = ["#E8EEF5", "#EAF4EA", "#FFF2CC", "#FCE4D6", "#EDE7F6", "#DDEBF7", "#F4F6F9"]
    labels = [
        ("SP问卷", "估计票价、时间行为参数"),
        ("4月RP数据", "固定βp、βt并校准ASC"),
        ("6月普通均价", "形成样本外预测输入"),
        ("6月份额预测", "锁定逐日及均值预测"),
        ("真实份额验证", "计算误差并识别方向"),
        ("现实修正", "基于6月真实份额更新ASC"),
        ("敏感性与画像", "情景分析并解释异质性"),
    ]
    margin = 80
    box_w = 420
    box_h = 190
    gap_x = 145
    positions = [
        (margin, 120),
        (margin + box_w + gap_x, 120),
        (margin + 2 * (box_w + gap_x), 120),
        (margin + 2 * (box_w + gap_x), 500),
        (margin + box_w + gap_x, 500),
        (margin, 500),
        (margin + box_w + gap_x, 500),
    ]
    # Last box is placed under the center and linked from the reality correction box.
    positions[-1] = (margin + box_w + gap_x, 690)
    for i, ((title, subtitle), (x, y)) in enumerate(zip(labels, positions)):
        draw.rounded_rectangle((x, y, x + box_w, y + box_h), radius=20, fill=colors[i], outline="#8CA1B5", width=4)
        tb = draw.textbbox((0, 0), title, font=bold)
        draw.text((x + (box_w - (tb[2] - tb[0])) / 2, y + 38), title, fill="#17365D", font=bold)
        sb = draw.multiline_textbbox((0, 0), subtitle, font=small, spacing=8, align="center")
        draw.multiline_text((x + (box_w - (sb[2] - sb[0])) / 2, y + 105), subtitle, fill="#333333", font=small, spacing=8, align="center")
    def arrow(x1, y1, x2, y2):
        draw.line((x1, y1, x2, y2), fill="#2E74B5", width=8)
        angle = math.atan2(y2 - y1, x2 - x1)
        length = 24
        for delta in (2.55, -2.55):
            draw.line((x2, y2, x2 + length * math.cos(angle + delta), y2 + length * math.sin(angle + delta)), fill="#2E74B5", width=8)
    arrow(margin + box_w, 215, margin + box_w + gap_x, 215)
    arrow(margin + 2 * box_w + gap_x, 215, margin + 2 * (box_w + gap_x), 215)
    arrow(margin + 2 * (box_w + gap_x) + box_w / 2, 310, margin + 2 * (box_w + gap_x) + box_w / 2, 500)
    arrow(margin + 2 * (box_w + gap_x), 595, margin + 2 * box_w + gap_x, 595)
    arrow(margin + box_w + gap_x, 595, margin + box_w, 595)
    arrow(margin + box_w / 2, 690, margin + box_w + gap_x, 785)
    draw.text((80, 30), "论文技术路线：参数估计—现实校准—跨期预测—外部验证—情景分析", fill="#17365D", font=font)
    img.save(ROUTE_IMG, quality=95)


def read_data():
    model_wb = load_workbook(MODEL_FILE, data_only=True)
    model_ws = model_wb["模型参数表"]
    models = list(model_ws.iter_rows(min_row=2, values_only=True))

    cal_wb = load_workbook(CAL_FILE, data_only=True)
    cal_ws = cal_wb["4月RP校准基准表"]
    cal_rows = list(cal_ws.iter_rows(min_row=2, values_only=True))

    pred_wb = load_workbook(PRED_FILE, data_only=True)
    pred_ws = pred_wb["按日期预测结果"]
    pred_rows = list(pred_ws.iter_rows(min_row=2, values_only=True))

    emp_wb = load_workbook(EMP_FILE, data_only=True)
    asc_rows = list(emp_wb["4月校准ASC"].iter_rows(min_row=2, values_only=True))
    mean_rows = list(emp_wb["6月预测份额"].iter_rows(min_row=2, values_only=True))
    return models, cal_rows, pred_rows, asc_rows, mean_rows


def pct(value, digits=1):
    if value is None or value == "":
        return ""
    return f"{float(value) * 100:.{digits}f}%"


def build():
    make_route_image()
    models, cal_rows, pred_rows, asc_rows, mean_rows = read_data()
    doc = Document()
    configure_styles(doc)
    for section in doc.sections:
        configure_section(section)
        configure_header_footer(section)
    set_update_fields(doc, enabled=False)

    # Cover: editorial_cover pattern adapted for a Chinese academic draft.
    for _ in range(5):
        doc.add_paragraph()
    p = doc.add_paragraph()
    p.alignment = WD_ALIGN_PARAGRAPH.CENTER
    p.paragraph_format.first_line_indent = Pt(0)
    r = p.add_run("研究论文初稿")
    set_run_font(r, size=12, bold=True, color="7A5A00", cn_font="微软雅黑")
    p = doc.add_paragraph()
    p.alignment = WD_ALIGN_PARAGRAPH.CENTER
    p.paragraph_format.first_line_indent = Pt(0)
    p.paragraph_format.space_before = Pt(18)
    p.paragraph_format.space_after = Pt(12)
    r = p.add_run("空铁竞争背景下旅客出行方式选择模型构建、校准与实证分析")
    set_run_font(r, size=24, bold=True, color=TOKENS["heading_dark"], cn_font="微软雅黑")
    p = doc.add_paragraph()
    p.alignment = WD_ALIGN_PARAGRAPH.CENTER
    p.paragraph_format.first_line_indent = Pt(0)
    r = p.add_run("SP行为参数估计、RP校准、跨期预测与旅客异质性解释")
    set_run_font(r, size=13, color=TOKENS["heading_blue"], cn_font="微软雅黑")
    for _ in range(8):
        doc.add_paragraph()
    p = doc.add_paragraph()
    p.alignment = WD_ALIGN_PARAGRAPH.CENTER
    p.paragraph_format.first_line_indent = Pt(0)
    r = p.add_run("基于截至 2026 年 6 月 10 日已完成成果整理")
    set_run_font(r, size=11, color=TOKENS["muted"])
    p = doc.add_paragraph()
    p.alignment = WD_ALIGN_PARAGRAPH.CENTER
    p.paragraph_format.first_line_indent = Pt(0)
    r = p.add_run("6 月真实市场份额公布后补充外部验证与最终敏感性分析")
    set_run_font(r, size=10, italic=True, color=TOKENS["muted"])
    doc.add_page_break()

    add_heading(doc, "摘  要", 2)
    add_body(doc, "在高速铁路网络持续扩展与航空动态定价并存的背景下，旅客在民航和高铁之间的方式选择呈现出明显的距离差异、成本权衡和时间权衡。本文选取长沙—上海与上海—贵阳两个具有代表性的空铁竞争OD对，构建“SP问卷估计行为参数—4月RP数据校准ASC—输入6月普通均价进行预测—用真实份额开展样本外验证—现实修正与敏感性分析—人物画像解释异质性”的完整实证链条。研究基于最新问卷形成135名有效受访者和2160条选择观测，并通过识别全程选择单一方式等低信息量样本，确定总体模型（剔除）为论文主模型。主模型基于98名受访者、1568条观测估计得到ASC=0.272111、票价差系数βp=-0.878474、时间差系数βt=-0.740613，Pseudo R²为0.335。")
    add_body(doc, "在保持SP估计的票价与时间系数不变的条件下，本文利用2026年4月27日现实市场份额对两条线路的ASC进行校准，长沙—上海与上海—贵阳的校准ASC分别为0.173957和0.845316。随后将2026年6月1日至7日的航空与高铁普通均价、门到门时间差代入模型，得到两条线路的平均预测民航份额分别为38.24%和97.38%。逐日结果表明，长沙—上海的预测份额对航空票价波动更敏感；上海—贵阳由于时间优势较大，民航预测份额在各日均保持较高水平。人物画像分析进一步识别出强高铁型、高铁倾向型、均衡摇摆型、飞机倾向型和强飞机型五类旅客，其中出行目的与画像类型的关联最强，收入因素也具有统计显著性。")
    add_body(doc, "本文当前锁定6月原始预测值，不使用尚未公布的6月真实份额反向修改预测。待真实数据公布后，将按既定顺序完成预测误差计算、偏差来源解释、6月现实ASC修正以及民航票价与高铁提速敏感性分析。现阶段研究验证了SP与RP结合用于空铁市场份额预测的可操作性，也说明航空动态票价、线路距离和旅客结构共同决定空铁竞争结果。")
    p = doc.add_paragraph()
    p.paragraph_format.first_line_indent = Pt(0)
    r = p.add_run("关键词：")
    set_run_font(r, size=11, bold=True)
    r = p.add_run("空铁竞争；二元Logit；SP调查；RP校准；市场份额预测；人物画像")
    set_run_font(r, size=11)

    add_heading(doc, "Abstract", 2)
    add_body(doc, "Against the background of an expanding high-speed rail network and dynamic airline pricing, this study develops an empirical framework for intermodal passenger choice between air and high-speed rail. Two representative origin-destination pairs, Changsha-Shanghai and Shanghai-Guiyang, are examined through a sequential process that combines stated-preference estimation, revealed-preference calibration, out-of-sample prediction, external validation, reality-based recalibration, sensitivity analysis, and passenger profiling. The preferred pooled model after response screening uses 1,568 choice observations from 98 respondents and yields an alternative-specific constant of 0.272111, a fare-difference coefficient of -0.878474, and a travel-time-difference coefficient of -0.740613, with a pseudo R-squared of 0.335.")
    add_body(doc, "Using market shares observed on April 27, 2026, the alternative-specific constants are calibrated to 0.173957 for Changsha-Shanghai and 0.845316 for Shanghai-Guiyang. Applying average fares and door-to-door travel times for June 1-7 produces mean predicted air shares of 38.24% and 97.38%, respectively. Passenger profiling identifies five behavior-oriented segments and shows that trip purpose and income are more informative than gender in explaining heterogeneity. The June forecasts are preserved as ex ante predictions; external validation and final sensitivity analysis will be completed after the corresponding observed market shares become available.")
    p = doc.add_paragraph()
    p.paragraph_format.first_line_indent = Pt(0)
    r = p.add_run("Key words: ")
    set_run_font(r, size=11, bold=True)
    r = p.add_run("air-rail competition; binary Logit; stated preference; revealed preference calibration; market-share prediction; passenger profiling")
    set_run_font(r, size=11)
    doc.add_page_break()

    add_heading(doc, "目  录", 2)
    toc_items = [
        "第一章 绪论",
        "第二章 理论基础与研究方法",
        "第三章 数据来源与空铁竞争特征",
        "第四章 SP出行方式选择模型构建",
        "第五章 RP校准与6月市场份额预测",
        "第六章 现实修正与敏感性分析（待真实份额后完成）",
        "第七章 人物画像与异质性解释",
        "第八章 阶段性结论与展望",
        "参考文献",
        "附录A 真实份额公布后的更新清单",
    ]
    for item in toc_items:
        p = doc.add_paragraph()
        p.paragraph_format.first_line_indent = Pt(0)
        p.paragraph_format.left_indent = Cm(0.8)
        p.paragraph_format.right_indent = Cm(0.8)
        p.paragraph_format.space_after = Pt(8)
        r = p.add_run(item)
        set_run_font(r, size=11.5, bold=True if item.startswith(("第一", "第二", "第三", "第四", "第五", "第六", "第七", "第八")) else False, color=TOKENS["heading_dark"])
    p = doc.add_paragraph()
    p.paragraph_format.first_line_indent = Pt(0)
    p.alignment = WD_ALIGN_PARAGRAPH.CENTER
    r = p.add_run("注：本稿完成定稿排版后可在 Word 中插入自动目录并更新页码。")
    set_run_font(r, size=9, color=TOKENS["muted"], italic=True)
    doc.add_page_break()

    add_chapter(doc, "第一章 绪论")
    add_heading(doc, "1.1 研究背景")
    add_body(doc, "高速铁路和民航均承担中长距离旅客运输功能，但两者在速度、票价、站场区位、班次组织和服务可靠性方面存在显著差异。随着高铁网络密度提升和运行时间缩短，传统由民航主导的部分中长距离市场逐渐进入直接竞争区间。一般而言，短距离市场更有利于高铁，超长距离市场更有利于民航，而约800—1500公里区间往往同时具备较强的航空时间优势与高铁综合便利优势，是观察空铁竞争机制的关键范围。")
    add_body(doc, "从旅客决策角度看，空铁竞争并不是单一的票价比较或运行时间比较，而是门到门总成本、总耗时与方式固有偏好的综合权衡。航空公司采用收益管理和动态定价，同一出发日的票价会随购票时点、需求强度和航班剩余座位变化；高铁票价总体更稳定，但其站点可达性、准点性和市中心接驳优势能够降低旅客的隐性时间成本。因此，如果只用固定票价或单一时点数据衡量两种方式，容易低估现实市场中的波动与选择不确定性。")
    add_body(doc, "本研究以长沙—上海和上海—贵阳为典型线路。前者处于高铁具有较强竞争力的中长距离区间，后者距离更长、航空时间优势更突出。两条线路的现实民航份额存在明显差异，为检验统一行为参数能否经过线路层面的现实校准形成可解释预测提供了合适场景。")
    add_heading(doc, "1.2 研究意义")
    add_body(doc, "理论上，本文将随机效用理论和二元Logit模型应用于空铁竞争场景，并通过SP参数估计与RP份额校准的衔接，区分旅客对票价、时间的边际反应与特定线路中难以观测的方式固有偏好。该区分有助于避免仅用SP问卷直接预测现实市场而造成的系统偏差。")
    add_body(doc, "实证上，本文按照“先校准、后预测、再验证”的顺序组织数据。4月RP数据只用于确定校准锚点，6月普通均价用于形成样本外预测，6月真实市场份额则留作外部验证，避免在预测前使用验证信息。该设计使模型结果具备可复核性，也便于后续讨论预测偏高或偏低的原因。")
    add_body(doc, "实践上，票价敏感性、高铁提速情景和人物画像结果可为航空公司收益管理、高铁产品组织和综合运输服务设计提供参考。尤其是均衡摇摆型旅客，其选择更容易随票价差与时间差变化，是空铁双方重点争夺的客群。")
    add_heading(doc, "1.3 研究问题")
    add_body(doc, "本文围绕三个核心问题展开。第一，民航相对高铁的票价差和门到门时间差如何影响旅客选择，影响方向与强度是否显著？第二，基于SP问卷估计的行为参数能否通过RP市场份额校准后反映现实市场，并对后续月份形成不使用真实份额的样本外预测？第三，在完成外部验证与现实修正后，民航票价变化和高铁提速将如何改变两条线路的市场份额，不同旅客画像如何解释线路异质性与预测误差？")
    add_heading(doc, "1.4 研究内容")
    add_body(doc, "研究内容包括：梳理空铁竞争与旅客方式选择理论；设计包含票价和时间属性的SP情景问卷；构造差值型长表数据并进行样本筛查；估计总体与分OD二元Logit模型；利用4月现实份额校准ASC；输入6月普通均价完成逐日与均值预测；待真实份额公布后进行外部验证和现实修正；最后结合人物画像开展敏感性解释与差异化策略分析。")
    add_heading(doc, "1.5 技术路线")
    add_picture(doc, ROUTE_IMG, "图1-1 论文技术路线", width_cm=15.4, source="根据本研究实证流程绘制。")
    add_body(doc, "技术路线强调时间顺序和信息隔离：SP问卷负责识别价格与时间的行为参数；4月RP份额只负责校准线路ASC；6月普通均价形成预测输入；6月真实份额只在预测锁定后用于验证。验证完成后才能更新现实ASC并开展最终敏感性分析。")
    add_heading(doc, "1.6 研究特点与创新")
    add_body(doc, "第一，研究将SP与RP按功能分工结合，而不是把两类数据简单混合回归。第二，采用4月校准、6月预测和后续真实份额验证的跨期设计，能够区分拟合能力与预测能力。第三，航空票价使用出发前10天至前1天的普通均价，保留动态定价信息并形成统一预测口径。第四，人物画像不替代主预测模型，而是作为解释异质性、误差和策略含义的辅助分析层。")

    add_chapter(doc, "第二章 理论基础与研究方法")
    add_heading(doc, "2.1 空铁竞争与旅客方式选择")
    add_body(doc, "空铁竞争的本质是不同运输方式对同一出行需求的替代与分工。旅客并不直接选择某一项孤立属性，而是在给定出行目的、预算和时间约束下比较两种方式能够带来的综合效用。航空通常具有运行时间短、长距离效率高的优势，但机场接驳、值机安检和票价波动会增加总成本；高铁具有票价稳定、站点可达性较好和运行可靠性高等优势，但随着距离增加，车内时间和总耗时上升。")
    add_heading(doc, "2.2 随机效用理论与二元Logit模型")
    add_body(doc, "随机效用理论认为，旅客选择方案i获得的总效用可分为可观测效用Vi和不可观测随机项εi，即Ui=Vi+εi。旅客选择民航的条件是民航总效用大于高铁总效用。当两种方式的随机项独立且服从Gumbel极值I型分布时，可推导出具有闭式解的Logit选择概率。本文将高铁设置为基准方案，其系统效用归一化为0，民航效用写为：")
    add_equation(doc, "U_air = ASC + β_p(ΔP/100) + β_tΔT", "其中 ΔP=P_air-P_rail，单位为元；ΔT=T_air-T_rail，单位为小时。")
    add_equation(doc, "P_air = exp(U_air) / [1 + exp(U_air)]，P_rail = 1 - P_air")
    add_body(doc, "βp和βt分别反映票价差和时间差变化对民航效用的边际影响。由于ΔP按百元缩放，βp可解释为民航相对高铁每贵100元时对民航对数胜算的影响。ASC用于吸收未被票价与时间解释的方式固有偏好及线路环境差异。")
    add_heading(doc, "2.3 SP与RP数据的融合逻辑")
    add_body(doc, "SP数据通过人为设置多组票价和时间情景，能够在控制其他条件的情况下识别旅客对属性变化的反应，适合估计βp和βt。但SP选择发生在假设情景中，可能受到表述方式、样本结构和假设偏差影响。RP数据来自真实市场，能够反映现实约束，但票价、班次、季节和服务因素往往同时变化，不利于单独识别边际参数。")
    add_body(doc, "本文采用“SP估计斜率参数、RP校准截距”的融合方式。首先用SP样本估计统一的价格和时间系数；随后针对每个OD固定βp和βt，根据现实市场份额反推出能够使模型回代现实份额的ASC。这样既保留SP实验对属性效应的识别能力，又利用RP信息修正线路层面的现实偏好。")
    add_heading(doc, "2.4 变量定义与数据口径")
    add_table(doc,
              ["变量", "定义", "单位/编码", "预期方向"],
              [
                  ("Choice", "是否选择民航", "民航=1，高铁=0", "—"),
                  ("ΔP", "民航票价减高铁票价", "元；模型中除以100", "负"),
                  ("ΔT", "民航门到门时间减高铁门到门时间", "小时", "负"),
                  ("ASC", "民航相对于高铁的方式常数", "无量纲", "由线路环境决定"),
                  ("P_air", "模型预测的民航市场份额", "0—1", "—"),
              ],
              [1200, 3900, 1900, 1788],
              caption="表2-1 核心变量定义",
              source="根据问卷设计、参数标定脚本和论文实证分析脚本整理。")
    add_heading(doc, "2.5 RP校准方法")
    add_body(doc, "已知某一现实市场中的民航份额s，则民航相对高铁的现实效用差可由对数胜算得到。固定SP估计的βp与βt，将现实票价差和时间差代入，即可反推出校准ASC：")
    add_equation(doc, "ASC_cal = ln[s/(1-s)] - β_p(ΔP/100) - β_tΔT")
    add_body(doc, "该公式要求0<s<1。当份额接近0或1时，对数胜算会快速增大，因此校准应使用具有明确统计口径且不处于边界的市场份额。校准完成后，需要将ASC_cal与现实输入重新代入模型，检查回代份额是否与现实份额一致。")
    add_heading(doc, "2.6 预测、外部验证与敏感性分析")
    add_body(doc, "预测阶段保持βp、βt和4月校准ASC不变，仅更换为6月普通均价和对应门到门时间差，得到逐日预测份额及所有日期均值。外部验证阶段在预测结果已经锁定后录入6月真实份额，计算预测误差并判断方向。若需要开展面向6月现实市场的情景分析，则应进一步利用6月真实份额和6月基准输入计算新的现实ASC，再以该ASC作为敏感性分析锚点。")
    add_heading(doc, "2.7 评价指标")
    add_equation(doc, "预测误差 e = 预测民航份额 - 真实民航份额")
    add_equation(doc, "绝对误差 AE = |e|；多观测平均绝对误差 MAE = (1/n)Σ|e_i|")
    add_body(doc, "误差以百分点报告更便于解释。例如e=0.035表示预测民航份额比真实份额高3.5个百分点。正误差为预测偏高，负误差为预测偏低。对于两条线路的验证，除报告绝对误差外，还应结合票价波动、班次、可靠性、季节、旅客结构和抽样偏差解释误差来源。")

    add_chapter(doc, "第三章 数据来源与空铁竞争特征")
    add_heading(doc, "3.1 OD对选择依据")
    add_table(doc,
              ["OD对", "距离特征", "民航门到门", "高铁门到门", "研究定位"],
              [
                  ("长沙—上海", "约900公里，中长距离竞争区", "约5小时", "约7小时", "高铁仍具较强竞争力，现实民航份额约37%"),
                  ("上海—贵阳", "约1800公里，长距离航空优势区", "约6小时", "约10小时", "航空时间优势突出，现实民航份额约93%"),
              ],
              [1450, 1850, 1350, 1350, 2788],
              caption="表3-1 两条OD对的竞争特征",
              source="4月RP校准基准表及项目中期成果。")
    add_body(doc, "两条线路在距离、时间差和现实份额方面形成明显对照。长沙—上海用于观察航空在高铁优势区间内能否通过时间节约和价格变化争取客流；上海—贵阳用于观察当航空时间优势扩大后，票价变化是否仍会显著改变高位民航份额。")
    add_heading(doc, "3.2 运输服务特征与全程口径")
    add_body(doc, "本文统一采用门到门时间，而不只比较飞行时间和列车运行时间。民航门到门时间包含前往机场、值机安检与候机、飞行、落地出站及到达市区等环节；高铁门到门时间包含前往车站、安检候车、列车运行、出站及市区接驳。票价口径同样尽可能贴近旅客实际支付，其中航空价格已包含机建燃油费，高铁价格采用普通票价和接驳口径下的项目数据。")
    add_heading(doc, "3.3 SP问卷设计与样本剔除")
    add_body(doc, "问卷由人口属性题和16道空铁选择情景题构成，其中长沙—上海和上海—贵阳各8题。每道情景给出两种方式的全程票价与全程时间，受访者在民航和高铁之间作出选择。情景设计重点保证票价差ΔP与时间差ΔT具有独立变化，以避免两种属性同步变化造成系数混淆。")
    add_body(doc, "最新问卷文件包含165份回收记录，经基础有效性处理后保留135名受访者，形成2160条原始长表观测。论文主模型进一步识别在全部情景中始终选择同一方式的低信息量样本并进行剔除，最终使用98名受访者和1568条观测。该处理并非认定固定偏好旅客必然无效，而是为了降低完全单一选择对斜率参数识别和模型稳定性的影响。未剔除模型与分OD模型保留为对照。")
    add_heading(doc, "3.4 样本结构")
    add_picture(doc, IMG_SAMPLE, "图3-1 问卷样本结构", width_cm=15.4, source="人物画像分析.py输出。")
    add_body(doc, "样本中女性占54.1%，男性占45.9%；青年组和中青年组占比较高，46岁及以上样本相对较少。低收入与中收入样本合计占83.7%，休闲出行占85.2%，商务出行仅占14.8%。这种结构有利于观察普通休闲旅客的价格—时间权衡，但可能低估高收入与商务客群对航空时间效率的偏好，因此在解释预测误差时需要特别关注样本代表性。")
    add_heading(doc, "3.5 票价数据采集与普通均价")
    add_body(doc, "票价表覆盖2026年6月1日至7日两个OD对的出发日期，并记录每个出发日前10天至前1天的逐日价格。航空票价已包含机建燃油费；高铁票价在观察窗口内基本稳定。本文将十个提前购票日的简单平均定义为普通均价，并将其作为6月逐日预测输入。该口径能够概括完整提前购票窗口内旅客可能面对的平均价格，同时保留逐日序列用于分析动态波动。")
    add_heading(doc, "3.6 票价波动规律")
    add_picture(doc, IMG_PRICE, "图3-2 两条OD各出发日的航空普通均价", width_cm=15.4, source="票价表.xlsx与plot_ticket_price_trends.py。")
    add_body(doc, "长沙—上海航空票价的十天逐日序列均值约为766.0元，标准差为157.8元；上海—贵阳均值约为814.1元，标准差为113.0元。长沙—上海的波动更明显。按出发日普通均价观察，长沙—上海在6月3日最低、6月7日最高；上海—贵阳在6月7日最低、6月5日最高。航空价格在临近出发日时更容易上浮，而高铁价格总体稳定，说明后续情景分析应将民航票价变化作为重点，并将高铁提速作为另一项主要竞争变量。")
    add_heading(doc, "3.7 数据局限")
    add_body(doc, "第一，问卷样本偏年轻、休闲出行占比高，样本结构与现实商务市场可能存在差异。第二，票价数据仅覆盖一周出发日期和十天购票窗口，难以代表全年季节变化。第三，当前效用函数只纳入票价差和门到门时间差，尚未显式加入班次、准点率、退改签、舒适度和天气等变量。第四，4月现实份额为单一校准锚点，后续应扩大RP时间跨度并使用多期份额进行稳健性检验。")

    add_chapter(doc, "第四章 SP出行方式选择模型构建")
    add_heading(doc, "4.1 长表数据构造")
    add_body(doc, "每名受访者的16道选择题被转换为16行长表记录。因变量Choice在选择民航时取1、选择高铁时取0；解释变量为民航相对高铁的票价差和时间差。票价差按百元缩放，以提高系数可读性并避免数值过小。总体模型将两个OD合并估计统一参数，分OD模型分别估计线路参数，用于检验异质性。")
    add_heading(doc, "4.2 非理性样本识别与剔除")
    add_body(doc, "论文主模型采用剔除版。筛查重点包括验证题作答逻辑以及全部情景始终选择同一方式的样本。后者缺乏足够的选择变化，可能使价格和时间系数主要由少数发生切换的受访者决定。剔除后，主模型的Pseudo R²由未剔除总体模型的0.178提高至0.335，票价和时间系数的绝对值也有所增大，说明筛查后的样本更清晰地呈现属性权衡。")
    add_heading(doc, "4.3 模型设定")
    add_body(doc, "本文估计六个模型：总体剔除、总体不剔除、两条OD分别对应的剔除与不剔除模型。总体剔除模型作为正文主模型，原因是其样本筛查规则明确、拟合优度较高，并且能够为两条线路提供一套统一的行为参数。分OD模型只用于说明线路异质性，不直接承担6月预测任务；现实线路差异通过RP校准后的ASC吸收。")
    add_heading(doc, "4.4 参数估计结果")
    model_rows = []
    for row in models:
        model_rows.append((row[1], row[2], f"{row[3]:.3f}", f"{row[4]:.3f}", f"{row[5]:.3f}", f"{row[6]:.3f}", str(row[9])))
    add_table(doc,
              ["范围", "模型", "ASC", "βp", "βt", "Pseudo R²", "样本"],
              model_rows,
              [950, 2050, 850, 850, 850, 1100, 2138],
              caption="表4-1 SP模型参数估计与对比",
              source="模型参数表.xlsx。票价系数对应ΔP/100。",
              font_size=8.5)
    add_body(doc, "主模型的票价差系数与时间差系数均为负，符合效用理论预期：当民航相对高铁更贵或耗时更长时，旅客选择民航的概率下降。主模型ASC为0.272111，表示在票价和时间完全相同的假设条件下，样本总体对民航存在轻微正向固有偏好；但该数值不能直接等同于任一现实线路的方式偏好，仍需通过RP份额进行OD层面的校准。")
    add_heading(doc, "4.5 主模型选择")
    add_lead(doc, "正文主模型锁定为：总体模型（剔除）。分OD模型作为异质性对照，不作为6月市场份额预测模型。")
    add_body(doc, "总体剔除模型使用1568条观测、98名受访者，Pseudo R²为0.335，高于总体不剔除模型和两个分OD不剔除模型。其βp=-0.878474、βt=-0.740613，能够在同一行为参数框架下比较两条线路。若直接采用分OD模型进行预测，线路截距和斜率都同时变化，会使SP差异与现实市场差异难以区分。因此本文保持统一斜率参数，再使用现实份额校准每条线路的ASC。")
    add_heading(doc, "4.6 主模型结果解释")
    add_body(doc, "βp=-0.878474意味着，在其他条件不变时，民航相对高铁每贵100元，民航选择的对数胜算下降0.878。βt=-0.740613意味着，民航相对高铁每多耗时1小时，民航选择的对数胜算下降0.741。两者均表明旅客同时关注成本与效率。由于实际场景中民航通常更快，ΔT常为负，负的βt与负的ΔT相乘会提高民航效用；而民航通常更贵，正的ΔP与负的βp相乘会降低民航效用。空铁份额正是两种作用以及ASC共同平衡的结果。")

    add_chapter(doc, "第五章 RP校准与6月市场份额预测")
    add_heading(doc, "5.1 4月RP校准数据")
    cal_table_rows = []
    for row in cal_rows:
        cal_table_rows.append((row[2], int(row[3]), int(row[4]), int(row[5]), f"{row[6]:.0f}", f"{row[7]:.0f}", pct(row[9], 0)))
    add_table(doc,
              ["OD", "民航票价", "高铁票价", "ΔP", "民航时间", "高铁时间", "真实民航份额"],
              cal_table_rows,
              [1300, 1150, 1150, 950, 1200, 1200, 1838],
              caption="表5-1 2026年4月RP校准基准",
              source="4月RP校准基准表.xlsx；日期为2026年4月27日。",
              font_size=8.8)
    add_body(doc, "长沙—上海4月基准中，民航票价776元、高铁票价527元，门到门时间分别为5小时和7小时，现实民航份额为37%；上海—贵阳民航票价926元、高铁票价787元，门到门时间分别为6小时和10小时，现实民航份额为93%。两条线路在价格差和时间差方面均存在不同组合，能够用于校准线路层面的ASC。")
    add_heading(doc, "5.2 4月ASC校准")
    asc_table = []
    for row in asc_rows:
        asc_table.append((row[0], f"{row[8]:.6f}", f"{row[9]:.6f}", f"{row[10]:.4f}", pct(row[11], 0), pct(row[12], 0)))
    add_table(doc,
              ["OD", "主模型ASC", "校准ASC", "回代效用", "回代民航", "回代高铁"],
              asc_table,
              [1600, 1400, 1400, 1400, 1494, 1494],
              caption="表5-2 4月RP份额校准结果",
              source="论文实证分析结果.xlsx。",
              font_size=9)
    add_body(doc, "校准后，长沙—上海ASC由主模型的0.272111调整为0.173957，上海—贵阳调整为0.845316。后者明显更高，表明仅靠统一的票价和时间系数仍不足以解释上海—贵阳高达93%的现实民航份额，需要由线路ASC吸收更强的航空固有优势、距离效应、班次网络和客群结构等未观测因素。两个校准结果回代后均精确恢复4月现实份额，说明计算链条闭合。")
    add_heading(doc, "5.3 6月预测输入")
    add_body(doc, "6月预测严格使用2026年6月1日至7日的普通均价与既定门到门时间，不使用6月真实份额。长沙—上海七日民航普通均价为683—994元，高铁普通均价为521—529元，时间差固定为-2小时；上海—贵阳民航普通均价为747—889元，高铁普通均价为788—794元，时间差固定为-4小时。预测时分别使用4月校准得到的线路ASC。")
    for od in ("长沙-上海", "上海-贵阳"):
        rows = []
        for row in pred_rows:
            if row[2] == od and row[0] != "所有日期均值":
                date_text = row[0].strftime("%m-%d") if isinstance(row[0], datetime) else str(row[0])
                rows.append((date_text, row[1], int(row[3]), int(row[4]), int(row[5]), pct(row[9], 2)))
        add_table(doc,
                  ["日期", "星期", "民航均价", "高铁均价", "ΔP", "预测民航份额"],
                  rows,
                  [1100, 950, 1350, 1350, 1200, 2838],
                  caption=f"表5-3{'A' if od == '长沙-上海' else 'B'} {od}逐日预测输入与结果",
                  source="6月预测结果表.xlsx；普通均价口径。",
                  font_size=9)
    add_heading(doc, "5.4 6月预测结果")
    mean_table = []
    for row in mean_rows:
        mean_table.append((row[0], int(round(row[1])), int(round(row[2])), int(round(row[3])), f"{row[7]:.6f}", pct(row[9], 2), pct(row[10], 2)))
    add_table(doc,
              ["OD", "民航均价", "高铁均价", "ΔP", "校准ASC", "预测民航", "预测高铁"],
              mean_table,
              [1350, 1150, 1150, 900, 1300, 1469, 1469],
              caption="表5-4 6月所有日期均值预测",
              source="论文实证分析结果.xlsx与6月预测结果表.xlsx。",
              font_size=8.8)
    add_body(doc, "长沙—上海的七日平均预测民航份额为38.24%，接近4月校准锚点的37%，但逐日波动很大：当6月3日民航均价较低时预测份额达到64.19%，而6月7日民航与高铁价差扩大至465元时降至8.09%。这说明在时间差保持不变时，航空动态票价能够显著改变该线路的竞争位置。")
    add_body(doc, "上海—贵阳的七日平均预测民航份额为97.38%，各日预测值均高于95%。由于民航门到门时间比高铁少4小时，时间优势和较高校准ASC共同形成高位份额；即使部分日期航空票价略高，模型仍预测航空占据主导。这一结果也提示，后续真实份额验证对检验高位概率是否存在过度集中尤其重要。")
    add_heading(doc, "5.5 6月真实份额外部验证（待数据公布）")
    add_lead(doc, "本节不提前填入或推定6月真实市场份额。现有预测值已经锁定，真实份额公布后只用于外部验证。")
    add_table(doc,
              ["OD", "锁定预测民航份额", "真实民航份额", "预测误差", "绝对误差", "误差方向"],
              [("长沙—上海", "38.24%", "待录入", "待计算", "待计算", "待判断"),
               ("上海—贵阳", "97.38%", "待录入", "待计算", "待计算", "待判断")],
              [1500, 1750, 1450, 1300, 1300, 1488],
              caption="表5-5 6月预测外部验证表",
              source="预测值来自论文实证分析结果.xlsx；真实份额待公布。",
              font_size=9)
    add_heading(doc, "5.6 误差解释框架")
    add_body(doc, "若长沙—上海预测偏高，可能意味着问卷样本对航空时间优势反应过强，或实际市场中高铁班次、可靠性和市区接驳优势未被模型充分体现；若预测偏低，则可能与航空折扣、航班频次或出行旺季需求有关。上海—贵阳处于高位预测区间，若真实份额明显低于97.38%，应重点讨论Logit高位概率的饱和效应、现实替代交通、客群结构和单一4月锚点的限制。人物画像中青年、低中收入和休闲样本占比较高，也可能使模型与现实全体旅客存在结构差异。")

    add_chapter(doc, "第六章 现实修正与敏感性分析（待真实份额后完成）")
    add_lead(doc, "本章目前保留完整方法与执行顺序，不生成任何基于假设真实份额的敏感性结果。")
    add_heading(doc, "6.1 6月现实份额下的ASC修正")
    add_body(doc, "真实份额公布后，保持βp=-0.878474和βt=-0.740613不变，使用6月普通均价、时间差和真实民航份额重新计算各OD的ASC_6月。该ASC代表6月现实环境下未被票价与时间解释的综合偏好。")
    add_heading(doc, "6.2 4月ASC与6月ASC比较")
    add_body(doc, "比较两个时点的ASC能够判断线路固有偏好是否发生变化。若ASC_6月显著高于4月值，说明在控制票价和时间后，6月仍存在更强的航空偏好；若显著降低，则可能反映高铁服务改善、航空可靠性变化、季节结构或市场供给变化。该比较应结合误差方向和现实运营信息解释。")
    add_heading(doc, "6.3 民航票价敏感性")
    add_body(doc, "以6月普通均价、门到门时间和ASC_6月为基准，设置民航票价按一定比例下降或上升的情景，重新计算市场份额。重点报告每10%票价变化对应的民航份额变化、份额变化的非线性，以及使两种方式竞争格局发生明显改变的临界票价。")
    add_heading(doc, "6.4 高铁票价敏感性")
    add_body(doc, "由于观察期内高铁票价较稳定，高铁票价情景数量应适度控制，可作为辅助分析。其作用主要用于比较航空动态定价与高铁稳定定价对竞争结果的不同影响。")
    add_heading(doc, "6.5 高铁提速敏感性")
    add_body(doc, "建议设置高铁门到门时间缩短5%、10%、15%和20%的情景。在其他条件不变时，重新计算ΔT和市场份额，比较两条OD对高铁提速的反应差异。预计长沙—上海对提速更敏感，而上海—贵阳由于距离较长，需更大幅度时间改善才能明显改变航空主导格局。")
    add_heading(doc, "6.6 组合情景与执行顺序")
    add_body(doc, "组合情景同时改变民航票价和高铁时间，用于模拟航空促销与高铁提速共同发生的市场变化。严格执行顺序为：锁定现有6月预测结果；录入真实份额；计算误差和方向；结合人物画像及市场条件解释误差；重新计算6月现实ASC；基于普通均价和新ASC运行敏感性；导出表格、曲线与论文结论；最后同步更新Streamlit界面和论文实证结果文件。")

    add_chapter(doc, "第七章 人物画像与异质性解释")
    add_heading(doc, "7.1 五类人物画像")
    add_picture(doc, IMG_PERSONA, "图7-1 五类人物画像占比", width_cm=15.0, source="人物画像分析.py输出。")
    persona_rows = [
        ("强高铁型", "17 / 12.6%", "1.5%", "价格敏感，低收入与休闲旅客较多"),
        ("高铁倾向型", "12 / 8.9%", "29.7%", "青年、低成本休闲特征突出"),
        ("均衡摇摆型", "51 / 37.8%", "55.0%", "在成本与效率之间权衡，是主要争夺客群"),
        ("飞机倾向型", "47 / 34.8%", "76.9%", "更重视时间效率，中青年占比较高"),
        ("强飞机型", "8 / 5.9%", "96.1%", "时间刚需与商务属性更明显"),
    ]
    add_table(doc,
              ["画像", "人数/占比", "总体飞机选择率", "主要特征"],
              persona_rows,
              [1450, 1550, 1700, 4088],
              caption="表7-1 五类人物画像特征",
              source="人物画像_论文报告.md与人物画像_分析结果.xlsx。",
              font_size=9)
    add_body(doc, "均衡摇摆型和飞机倾向型合计占72.6%，构成样本主体。前者的选择更容易随价格差和时间差变化，是最具竞争价值的中间市场；后者总体偏向航空，但仍可能在票价差扩大或高铁显著提速时发生转移。强高铁型和强飞机型位于偏好两端，对一般幅度的属性变化反应相对有限。")
    add_heading(doc, "7.2 不同画像的OD飞机选择率")
    add_picture(doc, IMG_PERSONA_OD, "图7-2 各画像在两个OD上的飞机选择率", width_cm=15.2, source="人物画像分析.py输出。")
    add_body(doc, "所有画像在上海—贵阳上的飞机选择率都高于长沙—上海，说明线路距离和时间优势会系统性抬升航空吸引力。强高铁型在长沙—上海几乎不选择飞机，在上海—贵阳也只有极低比例；强飞机型在两个OD均保持高航空选择率。均衡摇摆型从长沙—上海的31.6%提高至上海—贵阳的78.4%，最能体现线路属性变化对中间客群的影响。")
    add_heading(doc, "7.3 收入、目的与画像关联")
    add_picture(doc, IMG_INCOME_PURPOSE, "图7-3 收入、出行目的与飞机选择率", width_cm=15.2, source="人物画像分析.py输出。")
    add_body(doc, "卡方检验显示，性别与画像类型的关联不显著（p=0.635），年龄合并分组也未达到显著水平（p=0.250）；收入合并分组达到5%显著水平（p=0.0405，Cramer's V=0.244），出行目的关联最强（p=0.000198，Cramer's V=0.404）。人口属性Logit结果中，休闲出行相对商务出行的系数为-1.319且高度显著，说明商务客群更偏向航空。低收入相对高收入的系数为-0.748，在10%水平附近显著。")
    add_heading(doc, "7.4 人物画像对预测误差的解释")
    add_body(doc, "人物画像可用于解释预测与现实之间的结构性偏差。样本中休闲出行占85.2%，青年和低中收入旅客占比较高，可能使估计结果更偏向价格敏感和高铁可达性。如果现实市场在某一时期商务客、临时出行者或高收入旅客占比更高，模型可能低估航空份额；反之，若现实市场以休闲和提前规划旅客为主，模型可能高估航空对时间优势的转化能力。误差解释应把画像结构与运营条件结合，而不能把偏差全部归因于参数。")
    add_heading(doc, "7.5 人物画像对敏感性结果的解释")
    add_body(doc, "未来敏感性分析中，民航降价最可能影响高铁倾向型和均衡摇摆型；高铁提速最可能影响均衡摇摆型和飞机倾向型。强高铁型主要受价格稳定、准点和站点可达性驱动，普通幅度的航空促销转化有限；强飞机型具有明显时间刚需，更可能对航班频次、改签便利和可靠性服务作出反应，而不是单纯受票价影响。")
    add_heading(doc, "7.6 差异化策略")
    add_body(doc, "高铁应重点稳固强高铁型和高铁倾向型客群，突出价格稳定、准点性、到发便利及休闲出行套餐；航空应重点服务飞机倾向型和强飞机型，突出时间节约、早晚高峰班次、改签便利和可靠性。对均衡摇摆型，应提高全程时间与全程成本信息透明度，并通过动态票价、空铁联运和场景化推荐降低选择不确定性。")

    add_chapter(doc, "第八章 阶段性结论与展望")
    add_heading(doc, "8.1 阶段性研究结论")
    add_body(doc, "第一，票价差和时间差均显著影响空铁选择。主模型中两项系数均为负，表明民航相对高铁越贵或越慢，民航选择概率越低。第二，经过筛查的总体模型具有更高拟合度，并能够为两条线路提供统一行为参数；线路现实差异适合通过ASC校准表达。第三，4月RP校准使模型准确回代现实份额，说明SP参数与RP校准的组合具有可操作性。第四，6月预测显示长沙—上海对航空票价波动更敏感，上海—贵阳则在明显时间优势和较高ASC作用下保持航空主导。第五，人物画像表明出行目的与收入是解释偏好异质性的关键因素，均衡摇摆型是空铁双方最具争夺价值的群体。")
    add_heading(doc, "8.2 理论与实证意义")
    add_body(doc, "本文将行为参数、现实校准、跨期预测和旅客画像组织为一条可复核的研究链条。与只报告回归系数相比，该框架更关注模型如何进入现实市场份额预测；与直接用现实份额拟合相比，该框架保留了样本外验证空间。人物画像则为解释统一模型无法完全覆盖的群体差异提供了补充。")
    add_heading(doc, "8.3 运输服务策略建议")
    add_body(doc, "航空公司应根据线路距离和客群结构实施差异化收益管理。长沙—上海需要控制临近出发日的价格上浮幅度，避免在高铁强竞争线路中快速丢失均衡型客群；上海—贵阳可在保持时间优势的同时强化航班频次、准点和退改签服务。高铁方面，长沙—上海应继续发挥稳定票价和市区可达性优势，上海—贵阳则应把提速、夕发朝至产品和服务舒适度作为削弱航空时间优势的主要方向。综合运输层面可通过空铁联运和信息整合减少旅客门到门决策成本。")
    add_heading(doc, "8.4 研究不足")
    add_body(doc, "本研究仍存在样本代表性、RP时间跨度、解释变量数量和市场份额数据频率等限制。特别是当前尚未获得6月真实市场份额，因此无法完成最终外部验证、现实ASC修正和敏感性结论。阶段性结论只反映已完成的数据和模型，不应替代真实份额公布后的最终结果。")
    add_heading(doc, "8.5 后续研究")
    add_body(doc, "后续将扩大RP数据时间跨度，增加班次、可靠性、退改签和舒适度等变量，获取更真实的购票提前期分布，并尝试使用多期市场份额进行滚动校准。真实份额公布后，应首先完成验证和误差解释，再开展基于6月现实ASC的敏感性分析，最后更新结论章、图表清单、Streamlit系统和汇报PPT。")

    add_chapter(doc, "参考文献")
    refs = [
        "[1] McFadden D. Conditional logit analysis of qualitative choice behavior. In: Zarembka P, ed. Frontiers in Econometrics. New York: Academic Press, 1974.",
        "[2] Ben-Akiva M, Lerman S R. Discrete Choice Analysis: Theory and Application to Travel Demand. Cambridge, MA: MIT Press, 1985.",
        "[3] Train K E. Discrete Choice Methods with Simulation. 2nd ed. Cambridge: Cambridge University Press, 2009.",
        "[4] 国家铁路局. 2024年铁道统计公报[R]. 2025.",
        "[5] 中国民用航空局. 2024年民航行业发展统计公报[R]. 2025.",
        "[6] CADAS民航数据平台. 典型OD空铁市场份额相关资料[DB/OL].",
        "[7] 问卷星. 空铁出行选择偏好调查数据[Z]. 2026.",
        "[8] 本项目组. 票价表、模型参数表、4月RP校准基准表、6月预测结果表及人物画像分析结果[Z]. 2026.",
    ]
    for ref in refs:
        p = doc.add_paragraph()
        p.paragraph_format.first_line_indent = Pt(0)
        p.paragraph_format.hanging_indent = Cm(0.74)
        p.paragraph_format.left_indent = Cm(0.74)
        p.paragraph_format.space_after = Pt(5)
        r = p.add_run(ref)
        set_run_font(r, size=10.5)

    add_chapter(doc, "附录A 真实份额公布后的更新清单")
    checklist = [
        ("1", "锁定并备份现有6月预测结果，不覆盖38.24%和97.38%的原预测均值。"),
        ("2", "将两条OD的6月真实民航、高铁份额录入验证表。"),
        ("3", "计算预测误差、绝对误差、百分点误差和误差方向。"),
        ("4", "结合票价波动、班次、可靠性、季节和人物画像解释偏差。"),
        ("5", "固定SP参数，使用6月普通均价和真实份额计算ASC_6月。"),
        ("6", "以ASC_6月为锚点运行民航票价、高铁票价、高铁提速和组合情景。"),
        ("7", "导出敏感性表格、曲线、临界变化与OD差异结论。"),
        ("8", "同步更新论文第五、六、八章，Streamlit界面和最终PPT。"),
    ]
    add_table(doc, ["顺序", "更新任务"], checklist, [900, 7888], caption="表A-1 后续更新顺序", source="根据论文主线和当前暂缓条件整理。", font_size=9.5)

    # Document properties.
    props = doc.core_properties
    props.title = "空铁竞争背景下旅客出行方式选择模型构建、校准与实证分析"
    props.subject = "SP参数估计、RP校准、6月预测与人物画像分析"
    props.author = "空铁竞争课题组"
    props.keywords = "空铁竞争, Logit, SP, RP校准, 市场份额预测, 人物画像"
    props.comments = "阶段性论文初稿；6月真实份额公布后补充外部验证和敏感性分析。"

    doc.save(OUT)
    print(OUT)


if __name__ == "__main__":
    build()
