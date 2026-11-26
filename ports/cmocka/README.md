# cmocka cmocka-2.0.2 on QNX 8.0

Upstream: https://gitlab.com/cmocka/cmocka.git

## Result

- aarch64le: built in 1 build round(s)
- x86_64: built in 1 build round(s)
- Target tests: not run

## Changes

- none: the project built with the QNX toolchain file as it is

## Reproduce

Run this from the PortPilot checkout on the Windows build host. Replay uses the saved recipe and patch,
builds any dependencies first, and does not call a model. Add `--plan` to inspect it without the SDP.

```
python -m portpilot replay cmocka
```
