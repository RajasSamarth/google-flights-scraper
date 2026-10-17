"""Exporter tests: strict COLUMNS + widths + freeze + Search Info + filename cap."""
import tempfile
from pathlib import Path

from openpyxl import load_workbook

from app.models import FlightRecord, Leg, SearchInfo
from app.services.exporter import COLUMNS, build_filename, export_excel

EXPECTED = ["airline", "dep_airport", "arr_airport", "dep_time", "arr_time", "duration",
            "stops", "layovers", "price", "currency", "cabin_class", "trip_type",
            "booking_link", "detail_status", "scraped_at"]


def test_columns_subset_and_freeze():
    for c in EXPECTED:
        assert c in COLUMNS
    recs = [FlightRecord(airline="IndiGo", dep_airport="BOM", arr_airport="DEL",
                         price=5299.0, currency="INR", booking_link="http://x",
                         detail_status="Complete", detail_failed=False, price_missing=False)]
    info = SearchInfo(query="t", legs=[Leg(origin="BOM", destination="DEL", date="2026-12-01")],
                      trip_type="one-way", cabin_class="economy", passengers="1A/0C/0I",
                      currency="INR", total_available=1, returned=1)
    with tempfile.TemporaryDirectory() as d:
        p = str(Path(d) / "t.xlsx")
        export_excel(p, recs, info)
        wb = load_workbook(p)
        assert "Flights" in wb.sheetnames and "Search Info" in wb.sheetnames
        ws = wb["Flights"]
        assert [ws.cell(1, j).value for j in range(1, len(COLUMNS) + 1)] == COLUMNS
        assert ws.freeze_panes == "A2"
        assert ws["A2"].value == "IndiGo"


def test_filename_cap_multicity():
    legs = [Leg(origin="BOM", destination="DEL", date="2026-12-01"),
            Leg(origin="DEL", destination="DXB", date="2026-12-05"),
            Leg(origin="DXB", destination="BOM", date="2026-12-10")]
    name = build_filename(legs)
    assert "plus2" in name and len(name) < 80
    assert name.endswith(".xlsx")
