# osqp v1.0.0 on QNX 8.0

Upstream: https://github.com/osqp/osqp.git

## Result

- aarch64le: built in 1 build round(s)
- x86_64: built in 2 build round(s)
- QNX 8.0 x86_64 QEMU: 3 of 3 reported CTest entries passed (3 PASS, 0 FAIL, 0 TIMEOUT, 0 SKIP; 0 unreported). Run: [triage_osqp_1](../../results/target_x86_64_triage_osqp_1.json) · [serial](../../results/serial_x86_64_triage_osqp_1.log).

## Changes

- AI patch round 1 (claude-opus-5-5): src/CMakeLists.txt - build candidate
- test triage round 1 (claude-opus-5-5): kept, recorded PASS 1 → 3

## Reproduce

Run this from the PortPilot checkout on the Windows build host. Replay uses the saved recipe and patch,
builds any dependencies first, and does not call a model. Add `--plan` to inspect it without the SDP.

```
python -m portpilot replay osqp
```
