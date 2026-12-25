#!/usr/bin/env python3
"""Static regression checks for the ESP32-C3 single-wire RMT configuration."""

from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
MAIN = (ROOT / "main" / "main.c").read_text(encoding="utf-8")
RMT = (ROOT / "main" / "swire_rmt.c").read_text(encoding="utf-8")
HOST = (ROOT / "tools" / "telink_swire.py").read_text(encoding="utf-8")

assert ".swire_gpio = GPIO_NUM_4," in MAIN
assert ".address_len = 2," in MAIN, "TLSR826x must be the firmware default (2-byte address)."
assert 'default="tlsr826x"' in HOST, "The host helper must default to TLSR826x too."
assert ".swire_input_gpio = GPIO_NUM_4," in MAIN, (
    "The ESP32-C3 single-wire default must not remux UART0 GPIO21."
)
assert "#define SWIRE_FORCE_GPIO_TX 1" in RMT

install_start = RMT.index("static esp_err_t install_rmt(void)")
install_end = RMT.index("esp_err_t swire_rmt_init", install_start)
install = RMT[install_start:install_end]

assert install.index("rmt_new_rx_channel") < install.index("rmt_new_tx_channel")
tx_start = install.index("rmt_new_tx_channel")
tx_guard = install.rfind("#if !SWIRE_FORCE_GPIO_TX", 0, tx_start)
tx_end = install.index("#endif", tx_start)
assert tx_guard >= 0 and tx_guard < tx_start < tx_end, (
    "RMT TX allocation must be excluded in the GPIO-TX single-wire profile."
)

assert "static gpio_num_t g_configured_gpio" in RMT
assert "static gpio_num_t g_configured_input_gpio" in RMT
assert "g_configured_gpio == gpio" in RMT
assert "g_configured_input_gpio == gpio" in RMT
assert "gpio_set_direction(g_cfg.gpio" not in install
assert "gpio_set_pull_mode(g_cfg.gpio" not in install

manual_begin = RMT[RMT.rindex("static void gpio_manual_begin(void)"):]
manual_begin = manual_begin[:manual_begin.index("static esp_err_t wait_for_level")]
assert "gpio_set_direction" not in manual_begin
assert "gpio_set_pull_mode" not in manual_begin

swire_pin_block = MAIN[MAIN.index('if (strcmp(target, "swire") == 0)'):]
assert "if (g_cfg.swire_gpio == gpio)" in swire_pin_block
sws_pin_block = MAIN[MAIN.index('if (strcmp(target, "sws") == 0)'):]
assert "if (g_cfg.swire_input_gpio == gpio)" in sws_pin_block

print("PASS: TLSR826x 2-byte address default in firmware and host helper")
print("PASS: GPIO4 shared TX/RX default")
print("PASS: no RMT TX channel in GPIO-TX single-wire profile")
print("PASS: RMT RX is initialized before optional RMT TX")
print("PASS: repeated GPIO configuration is idempotent")
print("PASS: GPIO mux is unchanged during RMT capture")
