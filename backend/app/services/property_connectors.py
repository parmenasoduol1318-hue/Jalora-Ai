"""Reusable connector adapters for authorized Jalora property sources.

Provider-specific network calls are intentionally absent until a source has
documented authorization and credentials.  CSV and fixture adapters provide
controlled, testable ingestion behavior; live REST/XML/webhook adapters can
implement the same interface later.
"""
from __future__ import annotations

import csv
import io
from dataclasses import dataclass
from typing import Iterable, Mapping, Protocol


@dataclass(frozen=True)
class ConnectorRecord:
    external_listing_id: str
    external_url: str
    listing: dict
    availability_status: str = "unconfirmed"


class PropertyConnector(Protocol):
    async def fetch_records(self) -> list[ConnectorRecord]:
        ...


class FixturePropertyConnector:
    def __init__(self, records: Iterable[Mapping[str, object]]) -> None:
        self.records = [dict(record) for record in records]

    async def fetch_records(self) -> list[ConnectorRecord]:
        return [
            ConnectorRecord(
                external_listing_id=str(record["external_listing_id"]),
                external_url=str(record.get("external_url", "")),
                listing=dict(record.get("listing", {})),
                availability_status=str(record.get("availability_status", "unconfirmed")),
            )
            for record in self.records
            if record.get("external_listing_id")
        ]


class CsvPropertyConnector:
    def __init__(self, csv_text: str, external_url_column: str = "external_url") -> None:
        self.csv_text = csv_text
        self.external_url_column = external_url_column

    async def fetch_records(self) -> list[ConnectorRecord]:
        reader = csv.DictReader(io.StringIO(self.csv_text))
        records: list[ConnectorRecord] = []
        for row in reader:
            external_id = str(row.pop("external_listing_id", "")).strip()
            if not external_id:
                continue
            external_url = str(row.pop(self.external_url_column, "")).strip()
            availability = str(row.pop("availability_status", "unconfirmed")).strip() or "unconfirmed"
            normalized: dict = {}
            for key, value in row.items():
                key = str(key).strip()
                if not key:
                    continue
                text = str(value).strip()
                if key in {"price", "bedrooms", "bathrooms", "area_sqm", "land_area_sqm"}:
                    if text:
                        try:
                            normalized[key] = float(text) if "." in text else int(text)
                        except ValueError:
                            normalized[key] = text
                else:
                    normalized[key] = text
            records.append(ConnectorRecord(
                external_listing_id=external_id,
                external_url=external_url,
                listing=normalized,
                availability_status=availability,
            ))
        return records
