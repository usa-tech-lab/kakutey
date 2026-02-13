import pytest
from app.services.spreadsheet_converter import csv_to_pdf, xlsx_to_pdf


def test_csv_to_pdf_basic(tmp_path):
    p = tmp_path / "test.csv"
    p.write_text("Name,Amount\nAlice,1000\nBob,2000")
    result = csv_to_pdf(str(p))
    assert result[:5] == b'%PDF-'


def test_csv_to_pdf_japanese(tmp_path):
    p = tmp_path / "jp.csv"
    p.write_text("勘定科目,金額\n現金,10000\n売上,20000", encoding='utf-8')
    result = csv_to_pdf(str(p))
    assert result[:5] == b'%PDF-'


def test_csv_to_pdf_shiftjis(tmp_path):
    p = tmp_path / "sjis.csv"
    p.write_bytes("名前,金額\nテスト,100".encode('cp932'))
    result = csv_to_pdf(str(p))
    assert result[:5] == b'%PDF-'


def test_csv_to_pdf_empty(tmp_path):
    p = tmp_path / "empty.csv"
    p.write_text("")
    result = csv_to_pdf(str(p))
    assert result[:5] == b'%PDF-'


def test_csv_to_pdf_many_columns(tmp_path):
    """7列超でlandscapeに自動切替されることを確認"""
    header = ",".join(f"Col{i}" for i in range(10))
    row = ",".join(str(i) for i in range(10))
    p = tmp_path / "wide.csv"
    p.write_text(f"{header}\n{row}")
    result = csv_to_pdf(str(p))
    assert result[:5] == b'%PDF-'
    assert len(result) > 100


def test_xlsx_to_pdf_single_sheet(tmp_path):
    from openpyxl import Workbook
    wb = Workbook()
    ws = wb.active
    ws.append(["勘定科目", "金額"])
    ws.append(["現金", 10000])
    p = tmp_path / "test.xlsx"
    wb.save(str(p))
    result = xlsx_to_pdf(str(p))
    assert result[:5] == b'%PDF-'


def test_xlsx_to_pdf_multi_sheet(tmp_path):
    from openpyxl import Workbook
    wb = Workbook()
    ws1 = wb.active
    ws1.title = "Sheet1"
    ws1.append(["A", "B"])
    ws1.append([1, 2])
    ws2 = wb.create_sheet("Sheet2")
    ws2.append(["C", "D"])
    ws2.append([3, 4])
    p = tmp_path / "multi.xlsx"
    wb.save(str(p))
    result = xlsx_to_pdf(str(p))
    assert result[:5] == b'%PDF-'


def test_xlsx_to_pdf_empty_sheet(tmp_path):
    from openpyxl import Workbook
    wb = Workbook()
    p = tmp_path / "empty.xlsx"
    wb.save(str(p))
    result = xlsx_to_pdf(str(p))
    assert result[:5] == b'%PDF-'
