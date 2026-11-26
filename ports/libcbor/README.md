# libcbor v0.14.0 on QNX 8.0

Upstream: https://github.com/PJK/libcbor.git

## Result

- aarch64le: built in 1 build round(s)
- x86_64: built in 1 build round(s)
- QNX 8.0 x86_64 QEMU: 28 of 28 reported CTest entries passed (28 PASS, 0 FAIL, 0 TIMEOUT, 0 SKIP; 0 unreported). Run: [fw2](../../results/target_x86_64_fw2.json) · [serial](../../results/serial_x86_64_fw2.log).

## Changes

- none: the project built with the QNX toolchain file as it is

## Reproduce

Run this from the PortPilot checkout on the Windows build host. Replay uses the saved recipe and patch,
builds any dependencies first, and does not call a model. Add `--plan` to inspect it without the SDP.

```
python -m portpilot replay libcbor
```
