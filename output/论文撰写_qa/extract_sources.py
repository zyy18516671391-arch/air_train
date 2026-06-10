from pathlib import Path
from zipfile import ZipFile
from xml.etree import ElementTree

from docx import Document
from openpyxl import load_workbook


ROOT = Path(r"E:\python\空铁竞争")
OUT = ROOT / "output" / "论文撰写_qa" / "source_extract.txt"


def emit(lines, text=""):
    lines.append(str(text))


def extract_docx(path, lines):
    emit(lines, f"\n===== DOCX: {path.relative_to(ROOT)} =====")
    doc = Document(path)
    for paragraph in doc.paragraphs:
        text = paragraph.text.strip()
        if text:
            emit(lines, text)
    for table_index, table in enumerate(doc.tables, 1):
        emit(lines, f"--- TABLE {table_index} ---")
        for row in table.rows:
            emit(lines, " | ".join(cell.text.replace("\n", " / ").strip() for cell in row.cells))


def extract_pptx(path, lines):
    emit(lines, f"\n===== PPTX: {path.relative_to(ROOT)} =====")
    with ZipFile(path) as archive:
        slide_names = sorted(
            (name for name in archive.namelist() if name.startswith("ppt/slides/slide") and name.endswith(".xml")),
            key=lambda name: int(Path(name).stem.replace("slide", "")),
        )
        slide_xml = [archive.read(name) for name in slide_names]
    for slide_index, xml in enumerate(slide_xml, 1):
        emit(lines, f"--- SLIDE {slide_index} ---")
        root = ElementTree.fromstring(xml)
        texts = [node.text.strip() for node in root.iter() if node.tag.endswith("}t") and node.text and node.text.strip()]
        if texts:
            emit(lines, " | ".join(texts))


def extract_xlsx(path, lines, max_rows=80, max_cols=24):
    emit(lines, f"\n===== XLSX: {path.relative_to(ROOT)} =====")
    workbook = load_workbook(path, data_only=True, read_only=True)
    for sheet in workbook.worksheets:
        emit(lines, f"--- SHEET: {sheet.title} ({sheet.max_row}x{sheet.max_column}) ---")
        shown = 0
        for row in sheet.iter_rows(min_row=1, max_row=min(sheet.max_row, max_rows), max_col=min(sheet.max_column, max_cols), values_only=True):
            values = ["" if value is None else str(value) for value in row]
            if any(values):
                emit(lines, " | ".join(values).rstrip(" |"))
                shown += 1
        if sheet.max_row > max_rows:
            emit(lines, f"[truncated after {shown} non-empty rows]")


def main():
    lines = []
    docx_files = [
        ROOT / "中期成果" / "0329.docx",
        ROOT / "中期成果" / "中期1.docx",
        ROOT / "中期成果" / "问卷终版.docx",
        ROOT / "空铁竞争背景下旅客出行方式选择模型构建与标定研究.docx",
    ]
    for path in docx_files:
        extract_docx(path, lines)

    extract_pptx(ROOT / "中期成果" / "中期汇报.pptx", lines)

    xlsx_files = [
        ROOT / "参数标定_回归结果汇总.xlsx",
        ROOT / "模型参数表.xlsx",
        ROOT / "4月RP校准基准表.xlsx",
        ROOT / "6月预测结果表.xlsx",
        ROOT / "论文实证分析结果.xlsx",
        ROOT / "票价表.xlsx",
        ROOT / "output" / "人物画像分析" / "人物画像_分析结果.xlsx",
    ]
    for path in xlsx_files:
        extract_xlsx(path, lines)

    for path in [
        ROOT / "output" / "人物画像分析" / "人物画像_论文报告.md",
        ROOT / "output" / "票价波动图" / "票价波动规律分析.txt",
        ROOT / "README_项目文件说明.md",
    ]:
        emit(lines, f"\n===== TEXT: {path.relative_to(ROOT)} =====")
        emit(lines, path.read_text(encoding="utf-8"))

    OUT.write_text("\n".join(lines), encoding="utf-8")
    print(OUT)


if __name__ == "__main__":
    main()
