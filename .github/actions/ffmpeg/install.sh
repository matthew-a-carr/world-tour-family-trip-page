#!/usr/bin/env bash
# Install ffmpeg from saved .deb files, downloading them only when this runner image has none (see action.yml).
set -uo pipefail
debs="$HOME/.cache/ffmpeg-debs"

# zscale converts iPhone HDR video; a build without it is no use to ingest.
works() { ffmpeg -hide_banner -filters 2>/dev/null | grep zscale >/dev/null; }

install_saved() {
  compgen -G "$debs/*.deb" >/dev/null || return 1
  sudo -E dpkg --refuse-downgrade -i "$debs"/*.deb >/dev/null && works
}

# Download into a new folder and swap it in only when complete, so a stall never spoils the saved set.
fetch() {
  local new
  new=$(mktemp -d) && mkdir "$new/partial" || return 1
  sudo timeout 90 apt-get update -qq &&
    sudo timeout 180 apt-get install -y -qq -f --download-only -o "Dir::Cache::archives=$new" ffmpeg >/dev/null || return 1
  sudo rm -rf "$new/partial" "$new/lock" && sudo chown -R "$(id -u)" "$new" || return 1
  rm -rf "$debs" && mkdir -p "$(dirname "$debs")" && mv "$new" "$debs"
}

fetch_and_install() {
  if fetch && install_saved; then echo "fetched=true" >> "$GITHUB_OUTPUT"; return 0; fi
  echo "::warning::Downloading ffmpeg from the Ubuntu mirror failed or timed out"
  return 1
}

if works; then echo "ffmpeg is already here"; exit 0; fi
echo 'Acquire::Retries "3"; Acquire::http::Timeout "30"; Acquire::https::Timeout "30";' | sudo tee /etc/apt/apt.conf.d/99timeouts >/dev/null

if [ "${EXACT:-}" = true ] && install_saved; then echo "Installed the saved packages"; exit 0; fi
fetch_and_install && exit 0
if install_saved; then echo "Installed packages saved on an earlier runner image"; exit 0; fi
sleep 10
fetch_and_install && exit 0
echo "::error::ffmpeg could not be installed: no saved packages and the Ubuntu mirror is not answering"
exit 1
