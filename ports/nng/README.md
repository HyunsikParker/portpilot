# nng v2.1.0 on QNX 8.0

Upstream: https://github.com/nanomsg/nng.git

## Result

- aarch64le: built in 1 build round(s)
- x86_64: built in 2 build round(s)
- QNX 8.0 x86_64 QEMU: 54 of 64 reported CTest entries passed (54 PASS, 4 FAIL, 6 TIMEOUT, 0 SKIP; 0 unreported). Run: [n2](../../results/target_x86_64_n2.json) · [serial](../../results/serial_x86_64_n2.log).

Failures and timeouts:

- `nng.platform.resolver_test`: fail (exit 1)
- `nng.platform.udp_test`: fail (exit 1)
- `nng.sp.reconnect_stress_test`: timeout (exit 137)
- `nng.sp.transport.inproc.inproc_test`: timeout (exit 137)
- `nng.sp.transport.ipc.ipc_test`: fail (exit 1)
- `nng.sp.transport.tcp.tcp_test`: timeout (exit 137)
- `nng.sp.transport.udp.udp_tran_test`: fail (exit 1)
- `nng.sp.transport.ws.ws_test`: timeout (exit 137)
- `nng.supplemental.websocket_test`: timeout (exit 137)
- `nng.inproc_lat`: timeout (exit 137)

## Changes

- posix_udp.c: <sys/errno.h> -> <errno.h>

## Reproduce

Run this from the PortPilot checkout on the Windows build host. Replay uses the saved recipe and patch,
builds any dependencies first, and does not call a model. Add `--plan` to inspect it without the SDP.

```
python -m portpilot replay nng
```
