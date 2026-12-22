# Link profiles

One YAML file per link (`emulator/profile.py` parses them; `orchestrator/registry/profiles.yaml` lists them). Each
file's header comment states its sources and assumptions.

| profile | link |
|---|---|
| `ideal` | lossless, fast: the reference |
| `leo_narrow` | 8 min narrowband LEO pass, 2400–9600 bit/s with elevation, bursty loss 8 % → 2 %, MTU 256 |
| `leo_broad` | 8 min broadband LEO pass, 0.1–1 Mbit/s, 1 % loss and one 50 ms burst at 240 s, MTU 1500 |
| `nb_iot` | 20 kbit/s, MTU 1280 |
| `ot_serial` | 9600 bit/s serial OT link |

