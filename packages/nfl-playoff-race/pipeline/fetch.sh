#!/usr/bin/env bash
# Fetch the two nflverse-data release files the pipeline reads (CC BY 4.0).
# Usage: pipeline/fetch.sh [raw_dir]   (default /tmp/raw)
set -euo pipefail
RAW="${1:-/tmp/raw}"
mkdir -p "$RAW"
BASE=https://github.com/nflverse/nflverse-data/releases/download
curl -fsSL "$BASE/schedules/games.parquet" -o "$RAW/nv_games.parquet"
curl -fsSL "$BASE/teams/teams_colors_logos.csv" -o "$RAW/teams.csv"
ls -l "$RAW"
