"""CSV parser for NOAA SWPC, catalog exports."""

import io
import csv
from typing import Any
import polars as pl
import structlog

from cosmos.logging import get_logger

logger = get_logger(__name__)

class CSVParser:
    """Parser for CSV files (used by NOAA SWPC, some catalog exports)."""
    
    @staticmethod
    def parse_csv(content: bytes, **kwargs) -> list[dict]:
        """Parse CSV content into list of records using Polars."""
        try:
            df = pl.read_csv(io.BytesIO(content), **kwargs)
            return df.to_dicts()
        except Exception as e:
            logger.error("csv_parse_failed", error=str(e))
            return []
    
    @staticmethod
    def parse_csv_streaming(content: bytes, batch_size: int = 10000, **kwargs):
        """Parse large CSV in batches."""
        try:
            df = pl.read_csv(io.BytesIO(content), **kwargs)
            for i in range(0, len(df), batch_size):
                yield df.slice(i, batch_size).to_dicts()
        except Exception as e:
            logger.error("csv_stream_parse_failed", error=str(e))
            yield []
    
    @staticmethod
    def parse_noaa_swpc(content: bytes) -> list[dict]:
        """Parse NOAA SWPC specific CSV formats."""
        text = content.decode("utf-8", errors="ignore")
        lines = text.strip().split("\n")
        
        data_lines = [line for line in lines if not line.startswith("#") and line.strip()]
        if not data_lines:
            return []
        
        try:
            df = pl.read_csv(io.BytesIO("\n".join(data_lines).encode()))
            return df.to_dicts()
        except Exception:
            return CSVParser._parse_delimited(data_lines)
    
    @staticmethod
    def _parse_delimited(lines: list[str]) -> list[dict]:
        """Parse space/tab delimited lines."""
        if not lines:
            return []
        
        first_line = lines[0]
        if "\t" in first_line:
            delimiter = "\t"
        else:
            delimiter = None
        
        reader = csv.DictReader(lines, delimiter=delimiter, skipinitialspace=True)
        return list(reader)