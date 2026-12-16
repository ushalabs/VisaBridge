# Renders architecture.mmd to a high-resolution PNG (scale 3) and an SVG with Mermaid CLI in Docker.
# Run from the repo root:  powershell -File docs/architecture/render.ps1
$ErrorActionPreference = 'Stop'
$dir = (Resolve-Path "$PSScriptRoot").Path
$img = 'mirror.gcr.io/minlag/mermaid-cli:12.0.0'
docker run --rm -v "${dir}:/data" $img -i /data/architecture.mmd -o /data/architecture.png -s 3 -b white
docker run --rm -v "${dir}:/data" $img -i /data/architecture.mmd -o /data/architecture.svg -b white
