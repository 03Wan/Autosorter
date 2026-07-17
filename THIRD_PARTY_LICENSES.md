# Third-party licenses

This file summarizes direct runtime and build dependencies. The generated release inventory lists the full transitive dependency closure from the exact build environment. This file is not legal advice.

| Package | Pinned version | Declared license | Release note |
|---|---:|---|---|
| PyQt6 | 6.10.2 | GPL-3.0-only or commercial | Official builds use the GPL-3.0-only distribution path documented in `DISTRIBUTION_LICENSE.md`. |
| PyQt6-Qt6 | 6.10.2 | LGPL-3.0 | Include required notices and license text. |
| PyQt6_sip | 13.11.1 | BSD-2-Clause | Include notice. |
| Send2Trash | 2.1.0 | BSD-3-Clause | Include notice. |
| watchdog | 6.0.0 | Apache-2.0 | Include notice and Apache license. |
| requests | 2.34.2 | Apache-2.0 | Include notice and Apache license. |
| keyring | 25.7.0 | MIT | Include notice. |
| PyInstaller | 6.19.0 | GPL-2.0-or-later with exception | Build-only dependency; preserve required notices. |
| packaging | 26.0 | Apache-2.0 OR BSD-2-Clause | Build-only dependency used by the release tooling. |

`build.py` copies the exact installed license files for the runtime dependency closure into `dist/licenses/` and generates `THIRD_PARTY_INVENTORY.txt`. The Windows release ZIP must include that directory together with `LICENSE`, `DISTRIBUTION_LICENSE.md`, and this file. Review the generated inventory before every release; do not publish when a required license file is missing.
