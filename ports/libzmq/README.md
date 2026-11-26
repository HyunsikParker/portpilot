# libzmq v4.3.5 on QNX 8.0

Upstream: https://github.com/zeromq/libzmq.git

## Result

- aarch64le: built in 2 build round(s)
- x86_64: built in 2 build round(s)
- QNX 8.0 x86_64 QEMU: 110 of 121 reported CTest entries passed (110 PASS, 3 FAIL, 4 TIMEOUT, 4 SKIP; 0 unreported). Run: [final1](../../results/target_x86_64_final1.json) · [serial](../../results/serial_x86_64_final1.log).

Failures and timeouts:

- `test_system`: fail (exit 1)
- `test_hwm_pubsub`: fail (exit 1)
- `test_router_mandatory`: timeout (exit 137)
- `test_shutdown_stress`: timeout (exit 137)
- `test_monitor`: timeout (exit 137)
- `test_reconnect_ivl`: fail (exit 1)
- `test_socks`: timeout (exit 137)

## Changes

- configure with CMAKE_POLICY_VERSION_MINIMUM=3.5 (old cmake_minimum_required)

## Reproduce

Run this from the PortPilot checkout on the Windows build host. Replay uses the saved recipe and patch,
builds any dependencies first, and does not call a model. Add `--plan` to inspect it without the SDP.

```
python -m portpilot replay libzmq
```
