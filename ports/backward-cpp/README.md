# backward-cpp v1.6 on QNX 8.0

Upstream: https://github.com/bombela/backward-cpp.git

## Result

- aarch64le: built in 2 build round(s)
- x86_64: built in 4 build round(s)
- QNX 8.0 x86_64 QEMU: 5 of 5 reported CTest entries passed (5 PASS, 0 FAIL, 0 TIMEOUT, 0 SKIP; 0 unreported). Run: [final1](../../results/target_x86_64_final1.json) · [serial](../../results/serial_x86_64_final1.log).

## Changes

- configure with CMAKE_POLICY_VERSION_MINIMUM=3.5 (old cmake_minimum_required)
- AI patch round 1 (claude-opus-5-5): backward.hpp, test/_test_main.cpp - build candidate
- AI patch round 2 (claude-opus-5-5): backward.hpp - build candidate

## Reproduce

Run this from the PortPilot checkout on the Windows build host. Replay uses the saved recipe and patch,
builds any dependencies first, and does not call a model. Add `--plan` to inspect it without the SDP.

```
python -m portpilot replay backward-cpp
```
