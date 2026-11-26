# ruckig v0.19.4 on QNX 8.0

Upstream: https://github.com/pantor/ruckig.git

## Result

- aarch64le: built in 2 build round(s)
- x86_64: built in 2 build round(s)
- QNX 8.0 x86_64 QEMU: 1 of 1 reported CTest entries passed (1 PASS, 0 FAIL, 0 TIMEOUT, 0 SKIP; 0 unreported). Run: [final1](../../results/target_x86_64_final1.json) · [serial](../../results/serial_x86_64_final1.log).

## Changes

- sockets
- doctest-std-headers

## Reproduce

Run this from the PortPilot checkout on the Windows build host. Replay uses the saved recipe and patch,
builds any dependencies first, and does not call a model. Add `--plan` to inspect it without the SDP.

```
python -m portpilot replay ruckig
```
