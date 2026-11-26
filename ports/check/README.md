# check 0.15.2 on QNX 8.0

Upstream: https://github.com/libcheck/check.git

## Result

- aarch64le: built in 1 build round(s)
- x86_64: built in 2 build round(s)
- Target tests: not run

## Changes

- AI patch round 1 (claude-opus-5-5): lib/libcompat.h - build candidate

## Reproduce

Run this from the PortPilot checkout on the Windows build host. Replay uses the saved recipe and patch,
builds any dependencies first, and does not call a model. Add `--plan` to inspect it without the SDP.

```
python -m portpilot replay check
```
