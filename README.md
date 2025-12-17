# Site Plan Dataset Pipeline

A production-grade data acquisition and cleaning pipeline for extracting architectural site plans from public U.S. county/city meeting agenda PDFs.

## Features

- **Web Crawling**: Crawl government websites for meeting agenda PDFs (static + JavaScript-rendered pages)
- **PDF Processing**: Extract embedded images from PDFs using PyMuPDF
- **AI Classification**: Classify images as "site plan" vs "not site plan" using CLIP
- **Image Processing**: Normalize, deduplicate, and validate images
- **Data Storage**: Store metadata in MongoDB with proper indexing
- **Quality Assurance**: Generate QA samples and pipeline statistics

## Quick Start

### Prerequisites

- Python 3.11+
- MongoDB (optional, for metadata storage)
- Chrome/Chromium (for JavaScript-heavy sites)

### Installation

```bash
# Clone the repository
cd siteplan-dataset

# Create virtual environment
python -m venv venv
source venv/bin/activate  # On Windows: venv\Scripts\activate

# Install in development mode
pip install -e .

# Copy environment template
cp .env.example .env
```

### Basic Usage

```bash
# Run complete pipeline for all sources
python -m siteplan all --source all

# Or run individual steps
python -m siteplan crawl --source all
python -m siteplan extract --source all
python -m siteplan classify --source all
python -m siteplan clean --source all
python -m siteplan store --source all
python -m siteplan qa --source all

# Run for a specific source
python -m siteplan all --source colusa-county-ca

# List all configured sources
python -m siteplan list-sources

# View statistics
python -m siteplan stats
```

### Command Options

```bash
# Limit PDFs downloaded per source
python -m siteplan crawl --source all --limit-pdfs 10

# Use GPU for classification (if available)
python -m siteplan classify --source all --device cuda

# Skip MongoDB storage
python -m siteplan all --source all --skip-store

# Verbose logging
python -m siteplan all --source all --log-level DEBUG
```

## Pipeline Steps

### 1. Crawl (`crawl`)

Discovers and downloads PDFs from configured government websites.

- Supports static HTML (requests) and dynamic JS (Selenium)
- Polite crawling with rate limiting and random delays
- Deduplication by SHA256 hash
- Creates `manifest.jsonl` for each source

### 2. Extract (`extract`)

Extracts images from downloaded PDFs.

- Uses PyMuPDF for embedded image extraction
- Falls back to page rendering if needed
- Filters tiny images (< 100px)
- Creates extraction manifest with page/position info

### 3. Classify (`classify`)

Classifies images using CLIP vision-language model.

- Compares image against positive (site plan) and negative prompts
- Scores based on similarity difference
- Configurable threshold (default: 0.15)
- Batched processing for efficiency

### 4. Clean (`clean`)

Normalizes and deduplicates site plan images.

- Validates images (corrupt detection)
- Normalizes to 1024x1024 PNG with padding
- Perceptual hash (pHash) deduplication
- Keeps highest-scoring version of duplicates

### 5. Store (`store`)

Ingests metadata into MongoDB.

- Upserts documents by SHA256 ID
- Creates indexes for common queries
- Tracks full provenance (PDF source, page, classification)

### 6. QA (`qa`)

Generates quality assurance samples and reports.

- Random sampling of cleaned images
- Pipeline statistics summary
- JSON/Markdown reports

## Configuration

### Pipeline Configuration (`configs/pipeline.yaml`)

```yaml
classification:
  model_name: "openai/clip-vit-base-patch32"
  threshold: 0.15
  batch_size: 16
  device: "cpu"
  
cleaning:
  target_size: 1024
  output_format: "png"
  dedupe_phash_dist: 8

download:
  timeout_sec: 30
  retries: 3
  sleep_min_sec: 1.0
  sleep_max_sec: 3.0
```

### Sources Configuration (`configs/counties.yaml`)

```yaml
sources:
  - name: colusa-county-ca
    start_urls:
      - "https://www.countyofcolusaca.gov/142/Planning-Commission"
    pdf_link_regex: ".*\\.pdf$"
    dynamic: false
    max_pages: 5
```

## Project Structure

```
siteplan-dataset/
├── configs/
│   ├── counties.yaml          # Source definitions (20 counties)
│   └── pipeline.yaml          # Pipeline settings
├── data/                      # Generated outputs (gitignored)
│   ├── raw_pdfs/
│   ├── extracted_images/
│   ├── clean_site_plans/
│   ├── qa_samples/
│   └── logs/
├── src/siteplan/
│   ├── acquisition/           # Crawling and downloading
│   ├── extraction/            # PDF image extraction
│   ├── classification/        # CLIP classification
│   ├── cleaning/              # Normalization and deduplication
│   ├── storage/               # MongoDB integration
│   ├── qa/                    # Quality assurance
│   ├── common/                # Shared utilities
│   └── cli.py                 # Command-line interface
├── scripts/
│   ├── run_all.sh             # Full pipeline script
│   ├── bootstrap_mongo.sh     # MongoDB setup
│   └── export_dataset.py      # Dataset export
└── tests/
```

## MongoDB Setup (Optional)

```bash
# Using Docker
./scripts/bootstrap_mongo.sh

# Or manually
docker run -d -p 27017:27017 --name siteplan-mongo mongo:7.0
```

The pipeline works without MongoDB - metadata is stored in JSONL manifests.

## Export Dataset

```bash
# Export cleaned dataset to ZIP
python scripts/export_dataset.py -o exports/

# Include raw images
python scripts/export_dataset.py --include-raw
```

## Development

```bash
# Install dev dependencies
pip install -e ".[dev]"

# Run tests
pytest

# Format code
black src/
ruff check src/

# Type checking
mypy src/
```

## Configured Sources (20)

1. Colusa County, CA
2. Palm Beach County, FL
3. Hillsborough County, FL
4. Whitman County, WA
5. Santa Fe County, NM
6. Lincoln County, SD
7. Bonner County, ID
8. Los Angeles County, CA
9. Maricopa County, AZ
10. Cook County, IL
11. King County, WA
12. Orange County, CA
13. Harris County, TX
14. Wayne County, MI
15. Travis County, TX
16. San Diego County, CA
17. Bexar County, TX
18. Clark County, NV
19. Multnomah County, OR
20. Allegheny County, PA

## Output Manifests

Each step produces JSONL manifests for debugging and resume capability:

- `data/raw_pdfs/<source>/manifest.jsonl` - Downloaded PDFs
- `data/extracted_images/<source>/manifest.jsonl` - Extracted images
- `data/extracted_images/<source>/classified.jsonl` - Classification results
- `data/clean_site_plans/<source>/manifest.jsonl` - Cleaned images

## License

MIT License

## Troubleshooting

### Selenium not working

```bash
pip install selenium webdriver-manager
```

Ensure Chrome/Chromium is installed on your system.

### CLIP model download issues

The first run downloads the CLIP model (~600MB). Ensure you have internet access and disk space.

### MongoDB connection refused

```bash
# Check if MongoDB is running
docker ps | grep mongo

# Start if stopped
docker start siteplan-mongo
```

### Out of memory during classification

Reduce batch size in `configs/pipeline.yaml`:

```yaml
classification:
  batch_size: 8  # Lower for less memory usage
```
