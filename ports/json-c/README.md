# json-c json-c-0.19-20260627 on QNX 8.0

Upstream: https://github.com/json-c/json-c.git

## Result

- aarch64le: built in 1 build round(s)
- x86_64: built in 1 build round(s)
- QNX 8.0 x86_64 QEMU: 27 of 28 reported CTest entries passed (27 PASS, 1 FAIL, 0 TIMEOUT, 0 SKIP; 0 unreported). Run: [final2](../../results/target_x86_64_final2.json) · [serial](../../results/serial_x86_64_final2.log).

Failures and timeouts:

- `test_json_patch`: fail (exit 1)

## Changes

- none: the project built with the QNX toolchain file as it is

## Reproduce

Run this from the PortPilot checkout on the Windows build host. Replay uses the saved recipe and patch,
builds any dependencies first, and does not call a model. Add `--plan` to inspect it without the SDP.

```
python -m portpilot replay json-c
```
