# Other people's work

This project wouldn't exist without these. Thank you.

| What | Where | Licence |
|---|---|---|
| [esphome-stream-server](https://github.com/oxan/esphome-stream-server) by Oxan van Leeuwen | `components/stream_server`, modified: see the top of `stream_server.cpp` | [GPL-3.0-or-later](components/stream_server/LICENSE.txt) |
| [cc2538-bsl](https://github.com/JelmerT/cc2538-bsl) by Jelmer Tiete, commit `70cb9f7` | `tools/cc2538_bsl.py` | BSD-3-Clause, at the top of the file |
| [OpenThread-TexasInstruments-firmware](https://github.com/Koenkk/OpenThread-TexasInstruments-firmware) and [ot-ti](https://github.com/Koenkk/ot-ti) by Koenkk and the OpenThread authors | Downloaded by `tools/patch_rcp.py` and `radio/build.sh`. `radio/ot-ti.patch` contains lines from it. | BSD-3-Clause |
| [OpenThread](https://github.com/openthread/openthread) | Downloaded by `radio/build.sh`. `radio/openthread.patch` contains lines from it. | BSD-3-Clause |
| TI SimpleLink SDK, FreeRTOS and Mbed TLS | Downloaded by `radio/build.sh`, and compiled into the E72's firmware | TI's own licence (for use with TI devices only), MIT, and Apache-2.0 |
| [ESPHome](https://github.com/esphome/esphome) | Compiled into the ESP8266's firmware | GPL-3.0 and MIT |

dady8889 found the parenthesis bug in the E72's firmware and published the first fix, in
[issue 7](https://github.com/Koenkk/OpenThread-TexasInstruments-firmware/issues/7).

The E72's firmware isn't in this repository. The build puts the licences that apply to it in
`radio-licences.txt`, next to the `.hex` file.
