#!/bin/sh
# A fresh volume can start directly. Existing volumes need a verified migration.
set -eu

data=${PERSISTENCE_DATA_PATH:?Missing Weaviate data path}
marker="$data/.onerag-weaviate-1.41"
if [ ! -d "$data" ] || [ ! -r "$data" ] || [ ! -w "$data" ] || [ ! -x "$data" ]; then
    echo "Weaviate volume is missing or inaccessible." >&2
    exit 78
fi

if [ ! -f "$marker" ] || [ -L "$marker" ]; then
    entries=$(ls -A "$data")
    if [ -n "$entries" ]; then
        echo "Existing Weaviate volume. Follow docs/weaviate-upgrade.md before starting 1.41." >&2
        exit 78
    fi
    touch "$marker"
fi
exec "$@"
