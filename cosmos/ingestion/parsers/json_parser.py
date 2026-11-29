"""JSON parser for JSON-based APIs."""

import json
from typing import Any
import structlog

from cosmos.logging import get_logger

logger = get_logger(__name__)

class JSONParser:
    """Parser for JSON-based APIs (Exoplanet Archive, MAST, JPL Horizons, NOAA)."""
    
    @staticmethod
    def parse_json_response(content: bytes) -> list[dict]:
        """Parse JSON response into list of records."""
        data = json.loads(content.decode("utf-8"))
        
        if isinstance(data, list):
            return data
        elif isinstance(data, dict):
            for key in ["data", "results", "records", "items", "objects"]:
                if key in data and isinstance(data[key], list):
                    return data[key]
            return [data]
        return []
    
    @staticmethod
    def extract_fields(records: list[dict], field_mapping: dict[str, str]) -> list[dict]:
        """Extract and rename fields from records."""
        result = []
        for record in records:
            extracted = {}
            for target_field, source_field in field_mapping.items():
                value = record
                for part in source_field.split("."):
                    if isinstance(value, dict):
                        value = value.get(part)
                    else:
                        value = None
                        break
                extracted[target_field] = value
            result.append(extracted)
        return result
    
    @staticmethod
    def flatten_record(record: dict, parent_key: str = "", sep: str = ".") -> dict:
        """Flatten nested dictionary."""
        items = []
        for k, v in record.items():
            new_key = f"{parent_key}{sep}{k}" if parent_key else k
            if isinstance(v, dict):
                items.extend(JSONParser.flatten_record(v, new_key, sep=sep).items())
            else:
                items.append((new_key, v))
        return dict(items)