#!/bin/bash
# Run metrics evaluation script inside the container

echo "Running recommendation metrics evaluation..."
echo ""

docker-compose exec app python3 << 'PYTHON_SCRIPT'
import sys
sys.path.insert(0, '/app')

# Import the metrics script
exec(open('/app/scripts/metrics.py').read())
PYTHON_SCRIPT

