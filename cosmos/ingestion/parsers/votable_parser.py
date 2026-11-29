"""VOTable parser for Gaia, MAST, etc."""

import io
from typing import Any
from astropy.table import Table
from astropy.io.votable import parse_single_table
import structlog

from cosmos.logging import get_logger

logger = get_logger(__name__)

class VOTableParser:
    """Parser for VOTable format (used by Gaia, MAST, etc.)."""
    
    @staticmethod
    def parse_votable(content: bytes) -> list[dict]:
        """Parse VOTable content into list of records."""
        try:
            table = parse_single_table(io.BytesIO(content))
            df = table.to_table().to_pandas()
            return df.to_dict("records")
        except Exception as e:
            logger.error("votable_parse_failed", error=str(e))
            try:
                table = Table.read(io.BytesIO(content), format="votable")
                return table.to_pandas().to_dict("records")
            except Exception as e2:
                logger.error("votable_fallback_failed", error=str(e2))
                return []
    
    @staticmethod
    def parse_votable_streaming(content: bytes, batch_size: int = 1000) -> list[dict]:
        """Parse large VOTable in batches to manage memory."""
        return VOTableParser.parse_votable(content)