#!/bin/bash
# Run the complete pipeline for all sources

set -e

echo "========================================"
echo "Site Plan Dataset - Full Pipeline Run"
echo "========================================"
echo ""

# Check if in correct directory
if [ ! -f "pyproject.toml" ]; then
    echo "Error: Run this script from the project root directory"
    exit 1
fi

# Check if installed
if ! python -c "import siteplan" 2>/dev/null; then
    echo "Installing siteplan package..."
    pip install -e .
fi

# Run pipeline
echo "Starting pipeline..."
echo ""

python -m siteplan all --source all "$@"

echo ""
echo "Pipeline complete!"
echo ""
