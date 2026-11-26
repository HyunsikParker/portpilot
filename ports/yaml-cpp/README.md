# yaml-cpp yaml-cpp-0.9.0 on QNX 8.0

Upstream: https://github.com/jbeder/yaml-cpp.git

## Result

- aarch64le: built in 2 build round(s)
- x86_64: built in 1 build round(s)
- QNX 8.0 x86_64 QEMU: 0 of 1 reported CTest entries passed (0 PASS, 1 FAIL, 0 TIMEOUT, 0 SKIP; 0 unreported). Run: [final1](../../results/target_x86_64_final1.json) · [serial](../../results/serial_x86_64_final1.log).

Failures and timeouts:

- `yaml-cpp::test`: fail (exit 1)

## Changes

- test triage round 1 (claude-opus-5-5): UNFIXABLE

## Reproduce

Run this from the PortPilot checkout on the Windows build host. Replay uses the saved recipe and patch,
builds any dependencies first, and does not call a model. Add `--plan` to inspect it without the SDP.

```
python -m portpilot replay yaml-cpp
```
