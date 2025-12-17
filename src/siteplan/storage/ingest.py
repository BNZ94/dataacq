"""
Ingest cleaned images and metadata into MongoDB.
"""
from __future__ import annotations
from datetime import datetime
from pathlib import Path
from typing import Any, Generator

from ..common.config import get_data_path, load_pipeline_config, get_all_sources
from ..common.io import load_jsonl
from ..common.logging import get_logger, log_progress
from ..common.schemas import create_mongo_document
from .mongo import get_mongo_client, MongoClient

logger = get_logger(__name__)


def ingest_source(
    source_name: str,
    client: MongoClient | None = None,
    batch_size: int = 100,
) -> dict[str, int]:
    """
    Ingest all cleaned images for a source into MongoDB.
    
    Args:
        source_name: Source identifier
        client: MongoDB client (uses global if None)
        batch_size: Number of documents to insert at once
        
    Returns:
        Statistics dictionary
    """
    client = client or get_mongo_client()
    
    stats = {
        "total": 0,
        "inserted": 0,
        "updated": 0,
        "failed": 0,
    }
    
    # Load manifests
    clean_dir = get_data_path("clean_site_plans") / source_name
    clean_manifest = clean_dir / "manifest.jsonl"
    
    if not clean_manifest.exists():
        logger.warning(f"No clean manifest for {source_name}")
        return stats
    
    # Load supporting data
    images_dir = get_data_path("extracted_images") / source_name
    classified_manifest = images_dir / "classified.jsonl"
    
    pdf_dir = get_data_path("raw_pdfs") / source_name
    pdf_manifest = pdf_dir / "manifest.jsonl"
    
    # Build lookup tables
    classified_lookup = {}
    if classified_manifest.exists():
        for entry in load_jsonl(classified_manifest):
            key = entry.get("raw_image_path", "")
            classified_lookup[key] = entry
    
    pdf_lookup = {}
    if pdf_manifest.exists():
        for entry in load_jsonl(pdf_manifest):
            key = entry.get("pdf_local_path", "")
            pdf_lookup[key] = entry
    
    # Process clean images
    clean_entries = list(load_jsonl(clean_manifest))
    logger.info(f"Ingesting {len(clean_entries)} images for {source_name}")
    
    batch = []
    
    for i, clean_entry in enumerate(clean_entries):
        stats["total"] += 1
        
        try:
            # Get related data
            raw_path = clean_entry.get("original_raw_image_path", "")
            classified_entry = classified_lookup.get(raw_path, {})
            
            pdf_path = clean_entry.get("pdf_local_path", "")
            pdf_entry = pdf_lookup.get(pdf_path, {})
            
            # Build MongoDB document
            doc = _build_document(clean_entry, classified_entry, pdf_entry, source_name)
            
            batch.append(doc)
            
            # Insert batch
            if len(batch) >= batch_size:
                inserted = client.upsert_many(batch)
                stats["inserted"] += inserted
                batch = []
                
        except Exception as e:
            logger.error(f"Failed to process entry: {e}")
            stats["failed"] += 1
        
        log_progress(logger, i + 1, len(clean_entries), log_every=50)
    
    # Insert remaining
    if batch:
        inserted = client.upsert_many(batch)
        stats["inserted"] += inserted
    
    logger.info(
        f"Ingested {source_name}: "
        f"{stats['inserted']} inserted/updated, {stats['failed']} failed"
    )
    
    return stats


def _build_document(
    clean_entry: dict[str, Any],
    classified_entry: dict[str, Any],
    pdf_entry: dict[str, Any],
    source_name: str,
) -> dict[str, Any]:
    """Build a MongoDB document from pipeline entries."""
    sha256 = clean_entry.get("sha256", "")
    
    # Parse timestamps
    def parse_ts(ts):
        if isinstance(ts, str):
            try:
                return datetime.fromisoformat(ts.replace("Z", "+00:00"))
            except Exception:
                return datetime.utcnow()
        return ts or datetime.utcnow()
    
    doc = {
        "_id": f"sha256:{sha256}",
        "source_name": source_name,
        "source": {
            "pdf_url": clean_entry.get("pdf_url", ""),
            "pdf_local_path": clean_entry.get("pdf_local_path", ""),
            "page_number": clean_entry.get("page_number", 0),
        },
        "image": {
            "raw_path": clean_entry.get("original_raw_image_path", ""),
            "clean_path": clean_entry.get("clean_image_path", ""),
            "width": clean_entry.get("final_width", 0),
            "height": clean_entry.get("final_height", 0),
            "original_width": clean_entry.get("original_width", 0),
            "original_height": clean_entry.get("original_height", 0),
            "format": "png",
            "phash": clean_entry.get("phash", ""),
            "sha256": sha256,
        },
        "classification": {
            "label": classified_entry.get("label", "site_plan"),
            "score": classified_entry.get("score", clean_entry.get("classification_score", 0.0)),
            "positive_score": classified_entry.get("positive_score", 0.0),
            "negative_score": classified_entry.get("negative_score", 0.0),
            "model": classified_entry.get("model_id", clean_entry.get("classification_model", "")),
            "threshold": classified_entry.get("threshold", 0.0),
        },
        "timestamps": {
            "crawled_at": parse_ts(pdf_entry.get("discovered_at")),
            "extracted_at": parse_ts(classified_entry.get("extracted_at")),
            "classified_at": parse_ts(classified_entry.get("classified_at")),
            "processed_at": parse_ts(clean_entry.get("processed_at")),
            "ingested_at": datetime.utcnow(),
        },
    }
    
    return doc


def ingest_all_sources(
    client: MongoClient | None = None,
    batch_size: int = 100,
) -> dict[str, dict[str, int]]:
    """
    Ingest all sources into MongoDB.
    
    Args:
        client: MongoDB client (uses global if None)
        batch_size: Batch size for inserts
        
    Returns:
        Dictionary mapping source names to statistics
    """
    client = client or get_mongo_client()
    
    sources = get_all_sources()
    results = {}
    
    for source in sources:
        source_name = source.get("name")
        if source_name:
            results[source_name] = ingest_source(
                source_name=source_name,
                client=client,
                batch_size=batch_size,
            )
    
    return results


def get_ingestion_stats(client: MongoClient | None = None) -> dict[str, Any]:
    """
    Get statistics about ingested data.
    
    Args:
        client: MongoDB client (uses global if None)
        
    Returns:
        Statistics dictionary
    """
    client = client or get_mongo_client()
    
    try:
        # Total count
        total = client.count()
        
        # Count by source
        pipeline = [
            {"$group": {"_id": "$source_name", "count": {"$sum": 1}}},
            {"$sort": {"count": -1}},
        ]
        by_source = {doc["_id"]: doc["count"] for doc in client.aggregate(pipeline)}
        
        # Count by label
        pipeline = [
            {"$group": {"_id": "$classification.label", "count": {"$sum": 1}}},
        ]
        by_label = {doc["_id"]: doc["count"] for doc in client.aggregate(pipeline)}
        
        # Score statistics
        pipeline = [
            {
                "$group": {
                    "_id": None,
                    "avg_score": {"$avg": "$classification.score"},
                    "min_score": {"$min": "$classification.score"},
                    "max_score": {"$max": "$classification.score"},
                }
            }
        ]
        score_stats = list(client.aggregate(pipeline))
        
        return {
            "total_documents": total,
            "by_source": by_source,
            "by_label": by_label,
            "score_stats": score_stats[0] if score_stats else {},
        }
        
    except Exception as e:
        logger.error(f"Failed to get ingestion stats: {e}")
        return {"error": str(e)}
