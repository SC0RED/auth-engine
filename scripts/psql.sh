#!/bin/bash
# Quick PostgreSQL query helper

if [ $# -eq 0 ]; then
    # Interactive mode
    docker exec -i app-postgres psql -U app -d app
else
    # Execute query
    docker exec app-postgres psql -U app -d app -c "$@"
fi
