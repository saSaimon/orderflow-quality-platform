#!/usr/bin/env bash
# Project-local official distribution; pinned hashes from Grafana release assets.
set -euo pipefail
cd "$(dirname "$0")"
mkdir -p bin
version=v1.8.3
case "$(uname -s):$(uname -m)" in
 Darwin:arm64) archive="k6-${version}-macos-arm64.zip"; expected=ca33d6435a410f7c90e77bd345b2e71bb46fdbf1c1dfefcc3ab9c27ee62ad3da ;;
 Darwin:x86_64) archive="k6-${version}-macos-amd64.zip"; expected=f816ac5a5dd14f79c1debf7e7560f27196ab686056a119e2663b4a8db95fafd7 ;;
 Linux:x86_64) archive="k6-${version}-linux-amd64.tar.gz"; expected=c4f9525c6fbd544a27e9bd72edbb318627ecdb16a4b9cd0ffd8b6ea1006bd8a3 ;;
 Linux:aarch64|Linux:arm64) archive="k6-${version}-linux-arm64.tar.gz"; expected=dd9d25c3e3bae7d10c09b6255e7994690cbf4bc21a0c1174bf8176f4b8b3bf20 ;;
 *) echo "Unsupported auto-install platform. Install pinned k6 from official Grafana releases." >&2; exit 2 ;;
esac
cd bin
if [ ! -f "$archive" ]; then
  curl --fail --show-error --location --max-time 180 "https://github.com/grafana/k6/releases/download/$version/$archive" -o "$archive"
fi
printf '%s  %s\n' "$expected" "$archive" | shasum -a 256 -c -
case "$archive" in
 *.zip) unzip -oq "$archive"; directory="${archive%.zip}" ;;
 *.tar.gz) tar -xzf "$archive"; directory="${archive%.tar.gz}" ;;
esac
cp "$directory/k6" ./k6
chmod +x ./k6
./k6 version
