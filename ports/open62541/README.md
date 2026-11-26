# open62541 v1.5.10 on QNX 8.0

Upstream: https://github.com/open62541/open62541.git

## Result

- aarch64le: built in 4 build round(s)
- x86_64: built in 5 build round(s)
- QNX 8.0 x86_64 QEMU: 127 of 146 reported CTest entries passed (127 PASS, 18 FAIL, 1 TIMEOUT, 0 SKIP; 0 unreported). Run: [o2](../../results/target_x86_64_o2.json) · [serial](../../results/serial_x86_64_o2.log).

Failures and timeouts:

- `check_musl_inet_pton`: fail (exit 1)
- `check_types_builtin_json`: fail (exit 1)
- `check_pubsub_publish_json`: fail (exit 1)
- `check_eventloop_tcp`: fail (exit 1)
- `check_pubsub_pds`: fail (exit 1)
- `check_pubsub_state_machine`: fail (exit 1)
- `check_pubsub_state_machine_extra`: fail (exit 1)
- `check_pubsub_connection_udp`: fail (exit 1)
- `check_pubsub_publish`: fail (exit 1)
- `check_pubsub_get_state`: fail (exit 1)
- `check_pubsub_udp_unicast`: fail (exit 1)
- `check_pubsub_publisherid`: fail (exit 1)
- `check_pubsub_subscribe`: fail (exit 1)
- `check_pubsub_publishspeed`: fail (exit 1)
- `check_pubsub_offset`: fail (exit 139)
- `check_pubsub_subscribe_msgrcvtimeout`: fail (exit 1)
- `check_pubsub_informationmodel`: fail (exit 1)
- `check_pubsub_informationmodel_methods`: fail (exit 1)
- `check_client_subscriptions`: timeout (exit 137)

## Changes

- replayed open62541.patch
- force-include project queue header open62541_queue.h
- empty stub archives for -lpthread, -lrt; required symbols still link normally
- sockets
- AI patch round 1 (claude-opus-5-5): tests/CMakeLists.txt - build candidate

## Reproduce

Run this from the PortPilot checkout on the Windows build host. Replay uses the saved recipe and patch,
builds any dependencies first, and does not call a model. Add `--plan` to inspect it without the SDP.

```
python -m portpilot replay open62541
```
