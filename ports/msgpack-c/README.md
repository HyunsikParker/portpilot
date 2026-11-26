# msgpack-c c-7.0.2 on QNX 8.0

Upstream: https://github.com/msgpack/msgpack-c.git

## Result

- aarch64le: built in 2 build round(s)
- x86_64: built in 2 build round(s)
- QNX 8.0 x86_64 QEMU: 5 of 5 reported CTest entries passed (5 PASS, 0 FAIL, 0 TIMEOUT, 0 SKIP; 0 unreported). Run: [fw2](../../results/target_x86_64_fw2.json) · [serial](../../results/serial_x86_64_fw2.log).

## Changes

- regex

## Reproduce

Run this from the PortPilot checkout on the Windows build host. Replay uses the saved recipe and patch,
builds any dependencies first, and does not call a model. Add `--plan` to inspect it without the SDP.

```
python -m portpilot replay msgpack-c
```
