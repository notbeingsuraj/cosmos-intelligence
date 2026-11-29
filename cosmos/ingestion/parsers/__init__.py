"""Parsers for ingestion."""

from cosmos.ingestion.parsers.xml_parser import XMLParser
from cosmos.ingestion.parsers.json_parser import JSONParser
from cosmos.ingestion.parsers.votable_parser import VOTableParser
from cosmos.ingestion.parsers.fits_parser import FITSParser
from cosmos.ingestion.parsers.csv_parser import CSVParser

__all__ = [
    "XMLParser",
    "JSONParser",
    "VOTableParser",
    "FITSParser",
    "CSVParser",
]