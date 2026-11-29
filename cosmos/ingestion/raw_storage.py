"""Raw data storage with Parquet + xxh3 manifest."""

import os
import xxhash
import polars as pl
from datetime import datetime
from pathlib import Path
from typing import Optional
import structlog

from cosmos.config import settings
from cosmos.logging import get_logger

logger = get_logger(__name__)

class RawStorage:
    def __init__(self, source_id: str):
        self.source_id = source_id
        self.base_path = Path(settings.reporting.output_dir).parent / "raw" / source_id
        self.base_path.mkdir(parents=True, exist_ok=True)
    
    def _get_date_path(self, date: datetime) -> Path:
        date_str = date.strftime("%Y-%m-%d")
        path = self.base_path / date_str
        path.mkdir(parents=True, exist_ok=True)
        return path
    
    def _compute_hash(self, content: bytes) -> str:
        return xxhash.xxh3_64_hexdigest(content)
    
    async def write(
        self,
        record_id: str,
        raw_content: bytes,
        content_hash: str,
        url: str,
        metadata: dict,
    ) -> dict:
        date = datetime.utcnow()
        date_path = self._get_date_path(date)
        
        # Write raw content to Parquet batch
        batch_file = date_path / f"batch_{datetime.utcnow().strftime('%H%M%S')}.parquet"
        
        # Create or append to batch
        df = pl.DataFrame({
            "record_id": [record_id],
            "content_hash": [content_hash],
            "raw_content": [raw_content],
            "url": [url],
            "metadata": [metadata],
            "fetched_at": [datetime.utcnow()],
        })
        
        if batch_file.exists():
            existing = pl.read_parquet(batch_file)
            df = pl.concat([existing, df])
        
        df.write_parquet(batch_file, compression="snappy")
        
        # Update manifest
        manifest_file = date_path / "manifest.parquet"
        manifest_entry = {
            "source": self.source_id,
            "record_id": record_id,
            "content_hash": content_hash,
            "byte_size": len(raw_content),
            "url": url,
            "fetched_at": datetime.utcnow(),
            "batch_file": batch_file.name,
        }
        
        if manifest_file.exists():
            manifest = pl.read_parquet(manifest_file)
            manifest = pl.concat([manifest, pl.DataFrame([manifest_entry])])
        else:
            manifest = pl.DataFrame([manifest_entry])
        
        manifest.write_parquet(manifest_file, compression="snappy")
        
        return manifest_entry
    
    async def read_manifest(self, date: datetime) -> pl.DataFrame:
        manifest_file = self._get_date_path(date) / "manifest.parquet"
        if manifest_file.exists():
            return pl.read_parquet(manifest_file)
        return pl.DataFrame()
    
    def get_storage_stats(self) -> dict:
        total_size = 0
        total_files = 0
        for file in self.base_path.rglob("*.parquet"):
            total_size += file.stat().st_size
            total_files += 1
        return {
            "source": self.source_id,
            "total_size_bytes": total_size,
            "total_files": total_files,
            "base_path": str(self.base_path),
        }