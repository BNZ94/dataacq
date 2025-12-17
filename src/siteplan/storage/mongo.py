"""
MongoDB client and index management.
"""
from __future__ import annotations
import os
from typing import Any

from pymongo import MongoClient as PyMongoClient
from pymongo import ASCENDING, DESCENDING
from pymongo.errors import ConnectionFailure, ServerSelectionTimeoutError

from ..common.config import load_pipeline_config
from ..common.logging import get_logger

logger = get_logger(__name__)

# Global client instance
_mongo_client = None


class MongoClient:
    """MongoDB client wrapper for the siteplan database."""
    
    def __init__(
        self,
        uri: str | None = None,
        db_name: str | None = None,
        collection_name: str | None = None,
    ):
        """
        Initialize MongoDB client.
        
        Args:
            uri: MongoDB connection URI
            db_name: Database name
            collection_name: Collection name
        """
        config = load_pipeline_config()
        mongo_config = config.get("mongo", {})
        
        # Get URI from environment or config
        if uri is None:
            uri_env_var = mongo_config.get("uri_env_var", "MONGO_URI")
            uri = os.getenv(uri_env_var, mongo_config.get("default_uri", "mongodb://localhost:27017"))
        
        self.uri = uri
        self.db_name = db_name or mongo_config.get("db_name", "siteplan_dataset")
        self.collection_name = collection_name or mongo_config.get("collection_name", "site_plans")
        
        self._client = None
        self._db = None
        self._collection = None
    
    def connect(self) -> bool:
        """
        Connect to MongoDB.
        
        Returns:
            True if connection successful
        """
        try:
            self._client = PyMongoClient(
                self.uri,
                serverSelectionTimeoutMS=5000,
            )
            
            # Test connection
            self._client.admin.command("ping")
            
            self._db = self._client[self.db_name]
            self._collection = self._db[self.collection_name]
            
            logger.info(f"Connected to MongoDB: {self.db_name}.{self.collection_name}")
            return True
            
        except (ConnectionFailure, ServerSelectionTimeoutError) as e:
            logger.error(f"Failed to connect to MongoDB: {e}")
            return False
    
    @property
    def collection(self):
        """Get the collection, connecting if necessary."""
        if self._collection is None:
            self.connect()
        return self._collection
    
    @property
    def db(self):
        """Get the database, connecting if necessary."""
        if self._db is None:
            self.connect()
        return self._db
    
    def insert_one(self, document: dict[str, Any]) -> str | None:
        """
        Insert a single document.
        
        Args:
            document: Document to insert
            
        Returns:
            Inserted document ID or None if failed
        """
        try:
            result = self.collection.insert_one(document)
            return str(result.inserted_id)
        except Exception as e:
            logger.error(f"Failed to insert document: {e}")
            return None
    
    def upsert_one(self, document: dict[str, Any], id_field: str = "_id") -> bool:
        """
        Upsert a single document.
        
        Args:
            document: Document to upsert
            id_field: Field to use as unique identifier
            
        Returns:
            True if successful
        """
        try:
            filter_query = {id_field: document.get(id_field)}
            
            result = self.collection.replace_one(
                filter_query,
                document,
                upsert=True,
            )
            
            return result.acknowledged
            
        except Exception as e:
            logger.error(f"Failed to upsert document: {e}")
            return False
    
    def upsert_many(self, documents: list[dict[str, Any]], id_field: str = "_id") -> int:
        """
        Upsert multiple documents.
        
        Args:
            documents: Documents to upsert
            id_field: Field to use as unique identifier
            
        Returns:
            Number of successfully upserted documents
        """
        from pymongo import UpdateOne
        
        if not documents:
            return 0
        
        try:
            operations = [
                UpdateOne(
                    {id_field: doc.get(id_field)},
                    {"$set": doc},
                    upsert=True,
                )
                for doc in documents
            ]
            
            result = self.collection.bulk_write(operations)
            return result.upserted_count + result.modified_count
            
        except Exception as e:
            logger.error(f"Failed to upsert documents: {e}")
            return 0
    
    def find(
        self,
        query: dict[str, Any] | None = None,
        limit: int = 0,
        skip: int = 0,
        sort: list[tuple[str, int]] | None = None,
    ):
        """
        Find documents matching query.
        
        Args:
            query: MongoDB query filter
            limit: Maximum documents to return (0 = no limit)
            skip: Number of documents to skip
            sort: Sort specification
            
        Returns:
            Cursor over matching documents
        """
        query = query or {}
        cursor = self.collection.find(query)
        
        if sort:
            cursor = cursor.sort(sort)
        if skip > 0:
            cursor = cursor.skip(skip)
        if limit > 0:
            cursor = cursor.limit(limit)
        
        return cursor
    
    def count(self, query: dict[str, Any] | None = None) -> int:
        """
        Count documents matching query.
        
        Args:
            query: MongoDB query filter
            
        Returns:
            Document count
        """
        query = query or {}
        return self.collection.count_documents(query)
    
    def aggregate(self, pipeline: list[dict[str, Any]]):
        """
        Run an aggregation pipeline.
        
        Args:
            pipeline: Aggregation pipeline stages
            
        Returns:
            Cursor over results
        """
        return self.collection.aggregate(pipeline)
    
    def close(self) -> None:
        """Close the MongoDB connection."""
        if self._client is not None:
            self._client.close()
            self._client = None
            self._db = None
            self._collection = None


def get_mongo_client(force_new: bool = False) -> MongoClient:
    """
    Get the global MongoDB client instance.
    
    Args:
        force_new: Force creation of new instance
        
    Returns:
        MongoClient instance
    """
    global _mongo_client
    
    if _mongo_client is None or force_new:
        _mongo_client = MongoClient()
    
    return _mongo_client


def create_indexes(client: MongoClient | None = None) -> bool:
    """
    Create indexes for the collection.
    
    Args:
        client: MongoDB client (uses global if None)
        
    Returns:
        True if indexes created successfully
    """
    client = client or get_mongo_client()
    
    config = load_pipeline_config()
    mongo_config = config.get("mongo", {})
    index_specs = mongo_config.get("indexes", [])
    
    try:
        collection = client.collection
        
        # Create indexes from config
        for spec in index_specs:
            field = spec.get("field")
            idx_type = spec.get("type", "ascending")
            
            if not field:
                continue
            
            direction = ASCENDING if idx_type == "ascending" else DESCENDING
            
            collection.create_index([(field, direction)])
            logger.info(f"Created index on {field} ({idx_type})")
        
        # Create compound indexes
        collection.create_index([
            ("source_name", ASCENDING),
            ("classification.label", ASCENDING),
        ])
        logger.info("Created compound index on source_name + classification.label")
        
        return True
        
    except Exception as e:
        logger.error(f"Failed to create indexes: {e}")
        return False


def test_connection() -> bool:
    """
    Test MongoDB connection.
    
    Returns:
        True if connection successful
    """
    try:
        client = get_mongo_client(force_new=True)
        return client.connect()
    except Exception as e:
        logger.error(f"MongoDB connection test failed: {e}")
        return False
