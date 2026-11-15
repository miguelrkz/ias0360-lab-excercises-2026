#!/usr/bin/env bash
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
REPO_ROOT="$(cd "${SCRIPT_DIR}/.." && pwd)"
UF2_FILE="${SCRIPT_DIR}/lcd_sd_card_example/build/main.uf2"

if [[ ! -f "${UF2_FILE}" ]]; then
    echo "Binary not found: ${UF2_FILE}"
    echo "Running build first..."
    "${SCRIPT_DIR}/build_firmware.sh" pico2_w
fi

echo "Flashing ${UF2_FILE} to connected Pico board..."

docker run --rm \
    --privileged \
    -v /dev/bus/usb:/dev/bus/usb:z \
    -v "${REPO_ROOT}:/root" \
    ias0360-2026:latest bash -c "
        if ! picotool info -a >/dev/null 2>&1; then
            echo 'Waiting for Pico in BOOTSEL mode or running mode...'
        fi
        picotool load /root/homework2/lcd_sd_card_example/build/main.uf2 -f -x
    "

echo "Flash complete!"
