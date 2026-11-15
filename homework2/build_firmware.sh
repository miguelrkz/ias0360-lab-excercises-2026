#!/usr/bin/env bash
set -euo pipefail

BOARD="${1:-pico2_w}"
SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
REPO_ROOT="$(cd "${SCRIPT_DIR}/.." && pwd)"

echo "=========================================================="
echo " Building Homework 2 Pico Firmware for target: ${BOARD}"
echo "=========================================================="

docker run --rm \
    -v "${REPO_ROOT}:/root" \
    ias0360-2026:latest bash -c "
        set -euo pipefail
        cd /root/homework2/lcd_sd_card_example
        mkdir -p build && cd build
        cmake .. -DPICO_BOARD=${BOARD}
        make -j\$(nproc)
        chown -R 1000:1000 /root/homework2/lcd_sd_card_example/build
    "

echo ""
echo "Build complete! Output UF2:"
ls -lh "${SCRIPT_DIR}/lcd_sd_card_example/build/main.uf2"
echo "To flash: ./flash_firmware.sh"
