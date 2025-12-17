#!/bin/bash
# Bootstrap MongoDB in Docker and create indexes

set -e

MONGO_CONTAINER_NAME="siteplan-mongo"
MONGO_PORT=27017

echo "========================================"
echo "MongoDB Bootstrap Script"
echo "========================================"
echo ""

# Check if Docker is available
if ! command -v docker &> /dev/null; then
    echo "Error: Docker is not installed or not in PATH"
    echo "Please install Docker: https://docs.docker.com/get-docker/"
    exit 1
fi

# Check if container already exists
if docker ps -a --format '{{.Names}}' | grep -q "^${MONGO_CONTAINER_NAME}$"; then
    # Check if it's running
    if docker ps --format '{{.Names}}' | grep -q "^${MONGO_CONTAINER_NAME}$"; then
        echo "MongoDB container is already running"
    else
        echo "Starting existing MongoDB container..."
        docker start ${MONGO_CONTAINER_NAME}
    fi
else
    echo "Creating new MongoDB container..."
    docker run -d \
        --name ${MONGO_CONTAINER_NAME} \
        -p ${MONGO_PORT}:27017 \
        -v siteplan-mongo-data:/data/db \
        mongo:7.0
fi

# Wait for MongoDB to be ready
echo "Waiting for MongoDB to be ready..."
for i in {1..30}; do
    if docker exec ${MONGO_CONTAINER_NAME} mongosh --eval "db.adminCommand('ping')" &>/dev/null; then
        echo "MongoDB is ready!"
        break
    fi
    sleep 1
done

# Create indexes using Python
echo ""
echo "Creating indexes..."

if python -c "import siteplan" 2>/dev/null; then
    python -c "
from siteplan.storage import get_mongo_client, create_indexes

client = get_mongo_client()
if client.connect():
    create_indexes(client)
    print('Indexes created successfully')
else:
    print('Warning: Could not connect to MongoDB')
"
else
    echo "Warning: siteplan not installed, skipping index creation"
    echo "Run 'pip install -e .' and then run this script again"
fi

echo ""
echo "MongoDB setup complete!"
echo "Connection string: mongodb://localhost:${MONGO_PORT}"
echo ""
echo "Useful commands:"
echo "  docker logs ${MONGO_CONTAINER_NAME}     - View logs"
echo "  docker stop ${MONGO_CONTAINER_NAME}     - Stop MongoDB"
echo "  docker start ${MONGO_CONTAINER_NAME}    - Start MongoDB"
echo "  docker rm ${MONGO_CONTAINER_NAME}       - Remove container"
echo ""
