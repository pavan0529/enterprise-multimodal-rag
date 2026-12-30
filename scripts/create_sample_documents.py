"""Generate fictional technical test fixtures, not real company information."""
from pathlib import Path
import pymupdf as fitz
from docx import Document
from pptx import Presentation
from pptx.chart.data import CategoryChartData
from pptx.enum.chart import XL_CHART_TYPE
from pptx.util import Inches, Pt
from openpyxl import Workbook
from openpyxl.styles import Font, PatternFill

ROOT = Path(__file__).resolve().parents[1]
TARGET = ROOT / "data" / "documents"


def generate(target=TARGET):
    target.mkdir(parents=True, exist_ok=True)
    pdf = fitz.open()
    page = pdf.new_page()
    page.insert_text((72, 100), "Aster Digital | Company Overview", fontsize=26)
    page = pdf.new_page()
    page.insert_text((72, 85), "Aster Digital - Service Portfolio", fontsize=22)
    page.insert_textbox(fitz.Rect(72, 130, 520, 350),
        "Aster Digital is a fictional sample enterprise.\nIts services include data engineering, "
        "AI application development, and cloud modernization.\n"
        "The support desk operates Monday to Friday from 09:00 to 18:00 IST.\n"
        "The 2026 expansion plan targets Bengaluru, Hyderabad and Pune.",
        fontsize=14)
    pdf.new_page()  # intentionally blank
    pdf.save(target / "company_overview.pdf")
    pdf.close()

    word = Document()
    word.add_heading("Aster Digital | Employee Policy", level=0)
    word.add_paragraph("Fictional sample data for the assignment.")
    word.add_heading("Annual leave", level=1)
    word.add_paragraph("Full-time employees receive 18 days of annual leave each calendar year.")
    word.add_heading("Training", level=1)
    word.add_paragraph("Employees may request five paid training days each year, subject to manager approval.")
    word.save(target / "employee_policy.docx")

    slides = Presentation()
    slide = slides.slides.add_slide(slides.slide_layouts[0])
    slide.shapes.title.text = "Aster Digital"
    slide.placeholders[1].text = "2026 Strategy"  # decorative/title-only test
    slide = slides.slides.add_slide(slides.slide_layouts[5])
    slide.shapes.title.text = "Expansion Strategy"
    box = slide.shapes.add_textbox(Inches(1), Inches(1.5), Inches(8), Inches(3))
    frame = box.text_frame
    frame.text = "2026 expansion targets three new markets:"
    for city in ("Bengaluru", "Hyderabad", "Pune"):
        p = frame.add_paragraph()
        p.text = city
        p.font.size = Pt(24)
    slide = slides.slides.add_slide(slides.slide_layouts[5])
    slide.shapes.title.text = "Quarterly Revenue (INR lakh)"
    chart_data = CategoryChartData()
    chart_data.categories = ["Q1", "Q2", "Q3", "Q4"]
    chart_data.add_series("Revenue", (100, 120, 130, 150))
    slide.shapes.add_chart(XL_CHART_TYPE.COLUMN_CLUSTERED, Inches(1), Inches(1.3),
                           Inches(8), Inches(4.8), chart_data)
    slides.slides.add_slide(slides.slide_layouts[6])  # blank test
    slides.save(target / "business_strategy.pptx")

    workbook = Workbook()
    sheet = workbook.active
    sheet.title = "Revenue"
    sheet.append(["Year", "Quarter", "Revenue_INR_lakh"])
    for quarter, amount in zip(("Q1", "Q2", "Q3", "Q4"), (100, 120, 130, 150)):
        sheet.append([2026, quarter, amount])
    markets = workbook.create_sheet("Markets")
    markets.append(["Market", "Projected_Investment_INR_lakh"])
    for city, amount in (("Bengaluru", 40), ("Hyderabad", 35), ("Pune", 25)):
        markets.append([city, amount])
    for ws in workbook.worksheets:
        for cell in ws[1]:
            cell.font = Font(bold=True, color="FFFFFF")
            cell.fill = PatternFill("solid", fgColor="25496B")
        ws.freeze_panes = "A2"
        for col in ws.columns:
            ws.column_dimensions[col[0].column_letter].width = max(18, max(len(str(c.value)) for c in col) + 3)
    workbook.save(target / "annual_revenue.xlsx")
    workbook.close()


if __name__ == "__main__":
    generate()
    print(f"Generated four fictional sample documents in {TARGET}")
