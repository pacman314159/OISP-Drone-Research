"""NimBLE 1.4.x vs Arduino core 3.3.x compatibility fix.

Arduino-ESP32 core 3.3.x no longer makes esp_timer_handle_t visible through the
headers NimBLE-Arduino 1.4.3 transitively includes, so its freertos NPL port
(nimble_npl_os.h, struct using `esp_timer_handle_t handle;`) fails to compile.

Fix: prepend `#include "esp_timer.h"` directly to the vendored
nimble_npl_os.h. A LibraryBuilder env Append(CPPFLAGS) did NOT reach the
compile command in this PlatformIO setup, and a global -include flag broke the
bootloader sub-build (no esp_timer include path there) — so patch the header.

Idempotent: skips when the include is already present.
Referenced from platformio.ini (`extra_scripts = pre:...`), lives in git.
"""
Import("env")
import os

libdeps_dir = env.subst("$PROJECT_LIBDEPS_DIR")
for env_name in os.listdir(libdeps_dir):
    header = os.path.join(libdeps_dir, env_name, "NimBLE-Arduino", "src",
                          "nimble", "porting", "npl", "freertos", "include",
                          "nimble", "nimble_npl_os.h")
    if not os.path.isfile(header):
        continue
    with open(header, "r", encoding="utf-8", errors="replace") as f:
        content = f.read()
    if "esp_timer.h" in content:
        print("[fix_nimble] %s already patched, skipping" % env_name)
        continue
    with open(header, "w", encoding="utf-8") as f:
        f.write('#include "esp_timer.h"  // NimBLE 1.4.x on Arduino core 3.3.x (see scripts/fix_nimble_esp_timer.py)\n' + content)
    print("[fix_nimble] patched %s -> %s" % (env_name, header))
