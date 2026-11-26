# paho-mqtt-c v1.3.16 on QNX 8.0

Upstream: https://github.com/eclipse-paho/paho.mqtt.c.git

## Result

- aarch64le: built in 2 build round(s)
- x86_64: built in 2 build round(s)
- Target tests: not run

## Changes

- force-include PortPilot endian helpers (htobe32, be32toh, ...)
- empty stub archives for -lpthread; required symbols still link normally

## Reproduce

Run this from the PortPilot checkout on the Windows build host. Replay uses the saved recipe and patch,
builds any dependencies first, and does not call a model. Add `--plan` to inspect it without the SDP.

```
python -m portpilot replay paho-mqtt-c
```
