"""
Storage module for MongoDB integration.
"""

from .mongo import MongoClient, get_mongo_client, create_indexes
from .ingest import ingest_source, ingest_all_sources

__all__ = [
    "MongoClient",
    "get_mongo_client",
    "create_indexes",
    "ingest_source",
    "ingest_all_sources",
]
