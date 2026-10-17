"""Exporter: strict COLUMNS + widths + freeze A2, blank=None. Sheets Flights + Search Info."""
from __future__ import annotations

from datetime import datetime
from openpyxl import Workbook
from openpyxl.styles import Font
from openpyxl.utils import get_column_letter

from app.models import FlightRecord, SearchInfo

COLUMNS = [
    "airline", "flight_no", "dep_airport", "arr_airport", "dep_time", "arr_time",
    "flight_date", "duration", "duration_min", "stops", "layovers", "price",
    "currency", "cabin_class", "trip_type", "booking_link", "detail_status",
    "scraped_at",
]
WIDTHS = {
    "airline": 18, "flight_no": 14, "dep_airport": 12, "arr_airport": 12,
    "dep_time": 10, "arr_time": 10, "flight_date": 12, "duration": 10,
    "duration_min": 12, "stops": 8, "layovers": 16, "price": 12,
    "currency": 9, "cabin_class": 12, "trip_type": 11, "booking_link": 40,
    "detail_status": 12, "scraped_at": 12,
}


def _clean(v):
    return None if v == "" else v  # blank -> None


def build_filename(legs) -> str:
    """Lesson 9: avoid overflow — 'FIRST +N legs' pattern for multi-city."""
    ts = datetime.now().strftime("%Y%m%d_%H%M")
    if not legs:
        loc = "SEARCH"
    elif len(legs) == 1:
        loc = f"{legs[0].origin}-{legs[0].destination}"
    else:
        loc = f"{legs[0].origin}-{legs[0].destination}_plus{len(legs) - 1}"
    return f"flights_{loc}_{ts}.xlsx"


def export_excel(path: str, records: list[FlightRecord], info: SearchInfo) -> str:
    wb = Workbook()
    ws = wb.active
    ws.title = "Flights"
    header_font = Font(bold=True)
    for j, col in enumerate(COLUMNS, start=1):
        cell = ws.cell(row=1, column=j, value=col)
        cell.font = header_font
        ws.column_dimensions[get_column_letter(j)].width = WIDTHS.get(col, 14)
    for i, r in enumerate(records, start=2):
        d = r.model_dump()
        for j, col in enumerate(COLUMNS, start=1):
            ws.cell(row=i, column=j, value=_clean(d.get(col)))
    ws.freeze_panes = "A2"
    ws.auto_filter.ref = f"A1:{get_column_letter(len(COLUMNS))}{max(1, len(records) + 1)}"

    ws2 = wb.create_sheet("Search Info")
    ws2.column_dimensions["A"].width = 18
    ws2.column_dimensions["B"].width = 60
    for k, v in info.model_dump().items():
        ws2.append([k, str(v)])
    ws2.freeze_panes = "A2"
    wb.save(path)
    return path
