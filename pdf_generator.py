import os
from fpdf import FPDF
import arabic_reshaper
from bidi.algorithm import get_display
from config import FONTS_DIR, EXPORTS_DIR

def reshape_arabic(text):
    """Reshape Arabic text for proper PDF rendering"""
    try:
        reshaped = arabic_reshaper.reshape(str(text))
        return get_display(reshaped)
    except:
        return str(text)

class ArabicPDF(FPDF):
    def __init__(self):
        super().__init__()
        self.add_font("Amiri", "", os.path.join(FONTS_DIR, "Amiri-Regular.ttf"), uni=True)
        self.add_font("Amiri", "B", os.path.join(FONTS_DIR, "Amiri-Bold.ttf"), uni=True)
        self.set_auto_page_break(auto=True, margin=15)

    def arabic_cell(self, w, h, txt, border=0, ln=0, align="R", fill=False, bold=False):
        if bold:
            self.set_font("Amiri", "B", self.font_size_pt)
        display_text = reshape_arabic(txt)
        self.cell(w, h, display_text, border=border, ln=ln, align=align, fill=fill)
        if bold:
            self.set_font("Amiri", "", self.font_size_pt)

    def arabic_multi_cell(self, w, h, txt, border=0, align="R", fill=False):
        display_text = reshape_arabic(txt)
        self.multi_cell(w, h, display_text, border=border, align=align, fill=fill)

    def header(self):
        self.set_font("Amiri", "B", 16)
        self.arabic_cell(0, 10, "مبادرة شارك جارك", ln=1, align="C", bold=True)
        self.set_font("Amiri", "", 10)
        self.arabic_cell(0, 6, "مبادرة خيرية تطوعية من قلب الموصل", ln=1, align="C")
        self.line(10, 30, 200, 30)
        self.ln(5)

    def footer(self):
        self.set_y(-15)
        self.set_font("Amiri", "", 8)
        self.arabic_cell(0, 10, reshape_arabic(f"صفحة {self.page_no()}"), align="C")

def generate_project_pdf(title, content, filename=None):
    os.makedirs(EXPORTS_DIR, exist_ok=True)
    pdf = ArabicPDF()
    pdf.add_page()
    pdf.set_font("Amiri", "B", 18)
    pdf.arabic_cell(0, 12, title, ln=1, align="C", bold=True)
    pdf.ln(5)
    pdf.set_font("Amiri", "", 12)
    for line in content.split("\n"):
        line = line.strip()
        if not line:
            pdf.ln(3)
            continue
        if line.startswith("#") or line.startswith("*"):
            pdf.set_font("Amiri", "B", 13)
            pdf.arabic_cell(0, 8, line.lstrip("#* "), ln=1, bold=True)
            pdf.set_font("Amiri", "", 12)
        else:
            pdf.arabic_multi_cell(0, 7, line)
    if not filename:
        filename = f"project_{hash(title) % 10000}.pdf"
    filepath = os.path.join(EXPORTS_DIR, filename)
    pdf.output(filepath)
    return filepath

def generate_campaign_report_pdf(campaign_data, donations, distributions):
    os.makedirs(EXPORTS_DIR, exist_ok=True)
    pdf = ArabicPDF()
    pdf.add_page()
    pdf.set_font("Amiri", "B", 18)
    pdf.arabic_cell(0, 12, f"تقرير حملة: {campaign_data['name']}", ln=1, align="C", bold=True)
    pdf.ln(5)
    pdf.set_font("Amiri", "", 12)
    info_lines = [
        f"الوصف: {campaign_data.get('description', '-')}",
        f"المبلغ المستهدف: {campaign_data.get('target_amount', 0):,.0f} د.ع",
        f"المبلغ المجموع: {campaign_data.get('collected_amount', 0):,.0f} د.ع",
        f"عدد المستفيدين: {campaign_data.get('beneficiaries', 0)}",
        f"المنطقة: {campaign_data.get('area', '-')}",
        f"الحالة: {campaign_data.get('status', '-')}",
    ]
    for line in info_lines:
        pdf.arabic_cell(0, 8, line, ln=1)
    pdf.ln(5)
    if donations:
        pdf.set_font("Amiri", "B", 14)
        pdf.arabic_cell(0, 10, "التبرعات:", ln=1, bold=True)
        pdf.set_font("Amiri", "", 11)
        for d in donations:
            pdf.arabic_cell(0, 7, f"- {d['donor_name']}: {d['amount']:,.0f} د.ع ({d['method']})", ln=1)
    filepath = os.path.join(EXPORTS_DIR, f"campaign_{campaign_data['id']}_report.pdf")
    pdf.output(filepath)
    return filepath

def generate_document_pdf(doc_type, data):
    os.makedirs(EXPORTS_DIR, exist_ok=True)
    pdf = ArabicPDF()
    pdf.add_page()
    pdf.set_font("Amiri", "B", 16)
    pdf.arabic_cell(0, 12, data.get("title", doc_type), ln=1, align="C", bold=True)
    pdf.ln(8)
    pdf.set_font("Amiri", "", 12)
    for line in data.get("content", "").split("\n"):
        if line.strip():
            pdf.arabic_multi_cell(0, 7, line.strip())
        else:
            pdf.ln(3)
    filepath = os.path.join(EXPORTS_DIR, f"doc_{doc_type}_{hash(str(data)) % 10000}.pdf")
    pdf.output(filepath)
    return filepath
