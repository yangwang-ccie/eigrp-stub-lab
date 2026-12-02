#!/usr/bin/env bash
# Import Cisco IOL XE into Docker via vrnetlab.
#   bash scripts/import-iol.sh "/path/to/refplat-xxxx.iso"       # full CML refplat ISO
#   bash scripts/import-iol.sh "/path/to/iol-xe-17-18-02.tar.gz"  # CML 2.10+ IOL archive
#   bash scripts/import-iol.sh "/path/to/x86_64_crb_linux-adventerprisek9-ms.iol" 17.12.01
# Result: docker image vrnetlab/cisco_iol:<ver>, also tagged :latest (used by lab.py)
set -euo pipefail

src=$1
ver=${2:-}
work=${VRNETLAB_DIR:-$HOME/vrnetlab}/cisco/iol
tmp_dir=$(mktemp -d)
trap 'rm -rf "$tmp_dir"' EXIT

command -v 7z >/dev/null || sudo DEBIAN_FRONTEND=noninteractive apt-get install -y -qq p7zip-full >/dev/null
rm -f "$work"/*.bin "$work"/iol-xe-*.tar.gz "$work"/ioll2-*.tar.gz

case "$src" in
  *.zip|*.ZIP)   # CML download = zip wrapping the refplat .iso
    iso=$(7z l -ba "$src" | grep -oE '[^ ]*\.iso$' | head -n1)
    [ -n "$iso" ] || { echo "no .iso inside $src"; exit 1; }
    echo "== unzipping $iso"
    7z e -y -bso0 -o"$tmp_dir" "$src" "$iso" >/dev/null
    src="$tmp_dir/$(basename "$iso")" ;;
esac

case "$src" in
  *.iso|*.ISO)
    echo "== searching ISO for IOL XE (L3) ..."
    listing=$(7z l -ba "$src")
    tgz=$(echo "$listing" | grep -oE '[^ ]*iol-xe-[0-9.-]+\.tar\.gz$' | grep -v ioll2 | head -n1 || true)
    bin=$(echo "$listing" | grep -oE '[^ ]*iol-xe-[0-9.-]+/[^ ]*\.iol$' | grep -v ioll2 | head -n1 || true)
    if [ -n "$tgz" ]; then
      echo "   found $tgz"
      7z e -y -bso0 -o"$work" "$src" "$tgz" >/dev/null
    elif [ -n "$bin" ]; then
      v=$(echo "$bin" | grep -oE 'iol-xe-[0-9.-]+' | sed 's/iol-xe-//; s/-/./g')
      echo "   found $bin (version $v)"
      mkdir -p "$tmp_dir/iolx"
      7z e -y -bso0 -o"$tmp_dir/iolx" "$src" "$bin" >/dev/null
      mv "$tmp_dir/iolx"/*.iol "$work/cisco_iol-$v.bin"
    else
      echo "no iol-xe found in ISO. IOL-related entries:"
      echo "$listing" | grep -i iol | head -n 20
      exit 1
    fi ;;
  *.tar.gz)
    cp "$src" "$work/" ;;
  *)
    [ -n "$ver" ] || { echo "give a version for a loose binary, e.g. 17.12.01"; exit 1; }
    cp "$src" "$work/cisco_iol-$ver.bin" ;;
esac

# CML 2.11+ archives: gzip'd layers + binary without .iol suffix -> peel it out ourselves as a loose .bin
for t in "$work"/iol-xe-*.tar.gz; do
  [ -e "$t" ] || continue
  v=$(basename "$t" .tar.gz | sed 's/^iol-xe-//; s/-/./g')
  for b in $(tar -xzOf "$t" manifest.json | grep -oE 'blobs/sha256/[0-9a-f]{64}'); do
    m=$(tar -xzOf "$t" "$b" 2>/dev/null | tar -tzvf - 2>/dev/null | awk '/^-/ && $NF ~ /(\.iol|linux-.*-ms)$/ {print $NF}' | tail -n1 || true)
    [ -n "$m" ] || m=$(tar -xzOf "$t" "$b" 2>/dev/null | tar -tvf - 2>/dev/null | awk '/^-/ && $NF ~ /(\.iol|linux-.*-ms)$/ {print $NF}' | tail -n1 || true)
    if [ -n "$m" ]; then
      echo "   extracting $m from $b -> cisco_iol-$v.bin"
      tar -xzOf "$t" "$b" | (tar -xzOf - "$m" 2>/dev/null || true) > "$work/cisco_iol-$v.bin"
      [ -s "$work/cisco_iol-$v.bin" ] || tar -xzOf "$t" "$b" | tar -xOf - "$m" > "$work/cisco_iol-$v.bin"
      chmod +x "$work/cisco_iol-$v.bin"
      rm -f "$t"
      break
    fi
  done
done

ls -la "$work" | grep -E '\.bin|\.tar\.gz' || true
cd "$work" && make docker-image > "$work/make-iol.log" 2>&1 || true
grep -iE 'error|Successfully|naming to' "$work/make-iol.log" | tail -n 5 || true
img=$(docker images vrnetlab/cisco_iol --format '{{.Repository}}:{{.Tag}}' | grep -v ':L2-' | grep -v ':latest' | head -n1)
docker tag "$img" vrnetlab/cisco_iol:latest
docker images vrnetlab/cisco_iol
rm -f "$work"/*.bin "$work"/iol-xe-*.tar.gz
