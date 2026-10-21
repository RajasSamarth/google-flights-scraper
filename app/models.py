"""Pydantic models: request validation + FlightRecord (BusinessRecord analogue)."""
from __future__ import annotations

import re
from datetime import date, datetime, timezone
from enum import Enum
from typing import Literal

from pydantic import BaseModel, Field, field_validator, model_validator

IATA_RE = re.compile(r"^[A-Z]{3}$")


class TripType(str, Enum):
    ONE_WAY = "one-way"
    ROUND_TRIP = "round-trip"
    MULTI_CITY = "multi-city"


class CabinClass(str, Enum):
    ECONOMY = "economy"
    PREMIUM = "premium"
    BUSINESS = "business"
    FIRST = "first"


class Leg(BaseModel):
    origin: str = Field(..., description="IATA code, e.g. BOM")
    destination: str = Field(..., description="IATA code, e.g. DEL")
    date: str = Field(..., description="YYYY-MM-DD")

    @field_validator("origin", "destination", mode="before")
    @classmethod
    def _upper_iata(cls, v: str) -> str:
        v = str(v).strip().upper()
        if not IATA_RE.match(v):
            raise ValueError(f"Invalid IATA code: {v!r}. Expected 3 uppercase letters.")
        return v

    @field_validator("date", mode="before")
    @classmethod
    def _valid_date(cls, v: str) -> str:
        try:
            datetime.strptime(str(v), "%Y-%m-%d")
        except ValueError:
            raise ValueError(f"Invalid date {v!r}. Expected YYYY-MM-DD.")
        return str(v)


class FlightSearchRequest(BaseModel):
    # Simple form (one-way / round-trip)
    departure: str | None = Field(default=None)
    destination: str | None = Field(default=None)
    outbound_date: str | None = Field(default=None)
    return_date: str | None = Field(default=None)
    # Multi-city form
    legs: list[Leg] | None = Field(default=None)

    trip_type: TripType = TripType.ONE_WAY
    adults: int = Field(default=1, ge=1, le=9)
    children: int = Field(default=0, ge=0, le=8)
    infants: int = Field(default=0, ge=0, le=4)
    cabin_class: CabinClass = CabinClass.ECONOMY
    currency: str = Field(default="USD", min_length=3, max_length=3)
    stops: Literal["any", "nonstop", "1-stop", "2-stops"] = "any"
    max_results: int = Field(default=50, ge=1, le=500)
    # Flight prices update every few minutes: skip the (short-TTL) result cache
    # and force a fresh live scrape for this search.
    force_fresh: bool = Field(default=False)

    # Optional post-scrape result filters (applied after merge/dedupe, before slicing).
    airlines: list[str] | None = Field(
        default=None, description="Keep only these airlines (case-insensitive substring match).")
    max_price: float | None = Field(
        default=None, ge=0, description="Keep only flights at or below this total price.")
    max_price_per_person: float | None = Field(
        default=None, ge=0,
        description="Keep only flights whose per-passenger price is at or below this value.")
    max_duration_minutes: int | None = Field(
        default=None, ge=1, description="Keep only flights at or below this total duration (minutes).")
    departure_time_from: str | None = Field(
        default=None, description="Earliest departure time, HH:MM or 'h:mm AM/PM'.")
    departure_time_to: str | None = Field(
        default=None, description="Latest departure time, HH:MM or 'h:mm AM/PM'.")
    sort_by: Literal["google", "price", "duration", "departure", "arrival"] = Field(
        default="google", description="Result order; 'google' keeps Google's ranking.")

    @field_validator("departure", "destination", mode="before")
    @classmethod
    def _upper_opt(cls, v):
        if v is None:
            return v
        v = str(v).strip().upper()
        if not IATA_RE.match(v):
            raise ValueError(f"Invalid IATA code: {v!r}.")
        return v

    @field_validator("outbound_date", "return_date", mode="before")
    @classmethod
    def _opt_date(cls, v):
        if v is None:
            return v
        try:
            datetime.strptime(str(v), "%Y-%m-%d")
        except ValueError:
            raise ValueError(f"Invalid date {v!r}. Expected YYYY-MM-DD.")
        return str(v)

    @field_validator("currency", mode="before")
    @classmethod
    def _upper_cur(cls, v):
        return str(v).strip().upper()

    @model_validator(mode="after")
    def _coherent(self):
        if self.legs:
            if self.trip_type != TripType.MULTI_CITY and len(self.legs) > 1:
                raise ValueError("legs with >1 entry requires trip_type='multi-city'.")
            if self.trip_type == TripType.MULTI_CITY and len(self.legs) < 2:
                raise ValueError("multi-city requires at least 2 legs.")
            return self
        # no legs -> require departure/destination/outbound_date
        if not self.departure or not self.destination or not self.outbound_date:
            raise ValueError("Provide either 'legs' or departure+destination+outbound_date.")
        if self.trip_type == TripType.ROUND_TRIP and not self.return_date:
            raise ValueError("round-trip requires return_date.")
        return self

    def effective_legs(self) -> list[Leg]:
        if self.legs:
            return list(self.legs)
        if self.trip_type == TripType.ROUND_TRIP and self.return_date:
            return [
                Leg(origin=self.departure, destination=self.destination, date=self.outbound_date),
                Leg(origin=self.destination, destination=self.departure, date=self.return_date),
            ]
        return [Leg(origin=self.departure, destination=self.destination, date=self.outbound_date)]


class FlightRecord(BaseModel):
    """BusinessRecord analogue. detail_failed/price_missing prevent silent skips."""

    airline: str | None = None
    flight_no: str | None = None
    dep_airport: str | None = None
    arr_airport: str | None = None
    dep_time: str | None = None
    arr_time: str | None = None
    flight_date: str | None = None
    duration: str | None = None
    duration_min: int | None = None
    stops: int | None = None
    layovers: str | None = None
    price: float | None = None
    currency: str | None = None
    cabin_class: str | None = None
    trip_type: str | None = None
    booking_link: str | None = None
    detail_status: Literal["Complete", "Skipped"] = "Skipped"
    detail_failed: bool = True
    price_missing: bool = True
    scraped_at: str = Field(default_factory=lambda: date.today().isoformat())

    def dedupe_key(self) -> tuple:
        # Lesson 2: never airline+route alone. Full key with flight_no+times+date+stops.
        # Normalize all whitespace (Google mixes regular/narrow-no-break spaces in times).
        def norm(v) -> str:
            return re.sub(r"\s+", " ", str(v or "").strip().lower())
        return (norm(self.airline), norm(self.flight_no), norm(self.dep_time),
                norm(self.arr_time), norm(self.flight_date), norm(self.stops))


class SearchInfo(BaseModel):
    query: str
    legs: list[Leg]
    trip_type: str
    cabin_class: str
    passengers: str
    currency: str
    total_available: int = 0
    returned: int = 0
    partial_note: str = ""
    scraped_at: str = Field(default_factory=lambda: datetime.now(timezone.utc).isoformat())
