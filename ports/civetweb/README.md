# civetweb v1.16 on QNX 8.0

Upstream: https://github.com/civetweb/civetweb.git

## Result

- aarch64le: built in 3 build round(s)
- x86_64: built in 4 build round(s)
- QNX 8.0 x86_64 QEMU: 43 of 50 reported CTest entries passed (43 PASS, 6 FAIL, 1 TIMEOUT, 0 SKIP; 0 unreported). Run: [c1](../../results/target_x86_64_c1.json) · [serial](../../results/serial_x86_64_c1.log).

Failures and timeouts:

- `test-publicserver-check-test-environment`: fail (exit 1)
- `test-publicserver-minimal-http-client`: fail (exit 1)
- `test-publicserver-minimal-https-client`: fail (exit 1)
- `test-publicserver-server-requests`: fail (exit 1)
- `test-publicserver-large-file`: timeout (exit 137)
- `test-timer-timer-periodic`: fail (exit 1)
- `test-timer-timer-mixed`: fail (exit 1)

## Changes

- replayed civetweb.patch
- configure with CMAKE_POLICY_VERSION_MINIMUM=3.5 (old cmake_minimum_required)
- sockets
- AI patch round 1 (claude-opus-5-5): unittest/CMakeLists.txt - build candidate
- test triage round 1 (claude-opus-5-5): UNFIXABLE

## Reproduce

Run this from the PortPilot checkout on the Windows build host. Replay uses the saved recipe and patch,
builds any dependencies first, and does not call a model. Add `--plan` to inspect it without the SDP.

```
python -m portpilot replay civetweb
```
