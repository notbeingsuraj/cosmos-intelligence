"""Ingestion adapters for COSMOS INTELLIGENCE."""

from cosmos.ingestion.adapters.nasa_ads import NasaAdsAdapter
from cosmos.ingestion.adapters.arxiv import ArxivAdapter
from cosmos.ingestion.adapters.exoplanet_archive import ExoplanetArchiveAdapter
from cosmos.ingestion.adapters.mast import MastAdapter
from cosmos.ingestion.adapters.jpl_horizons import JplHorizonsAdapter
from cosmos.ingestion.adapters.gaia_archive import GaiaArchiveAdapter
from cosmos.ingestion.adapters.noaa_swpc import NoaaSwpcAdapter

__all__ = [
    "NasaAdsAdapter",
    "ArxivAdapter",
    "ExoplanetArchiveAdapter",
    "MastAdapter",
    "JplHorizonsAdapter",
    "GaiaArchiveAdapter",
    "NoaaSwpcAdapter",
]