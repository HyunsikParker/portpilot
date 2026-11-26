# libarchive v3.8.11 on QNX 8.0

Upstream: https://github.com/libarchive/libarchive.git

## Result

- aarch64le: built in 2 build round(s)
- x86_64: built in 2 build round(s)
- QNX 8.0 x86_64 QEMU: 860 of 1137 reported CTest entries passed (860 PASS, 8 FAIL, 0 TIMEOUT, 269 SKIP; 0 unreported). Run: [triage_libarchive_1](../../results/target_x86_64_triage_libarchive_1.json) · [serial](../../results/serial_x86_64_triage_libarchive_1.log).

Failures and timeouts:

- `libarchive_test_archive_string_conversion_fail_c`: fail (exit 1)
- `libarchive_test_entry`: fail (exit 1)
- `libarchive_test_read_extract`: fail (exit 1)
- `libarchive_test_write_disk`: fail (exit 1)
- `libarchive_test_write_disk_perms`: fail (exit 1)
- `libarchive_test_write_format_zip_windows_path`: fail (exit 139)
- `bsdcpio_test_basic`: fail (exit 1)
- `bsdcpio_test_passthrough_reverse`: fail (exit 1)

## Changes

- linker launcher: object list to ld in its own response file (Windows command-line limit)
- test triage round 1 (claude-opus-5-5): kept, recorded PASS 816 → 860
- test triage round 2 (claude-opus-5-5): UNFIXABLE

## Reproduce

Run this from the PortPilot checkout on the Windows build host. Replay uses the saved recipe and patch,
builds any dependencies first, and does not call a model. Add `--plan` to inspect it without the SDP.

```
python -m portpilot replay libarchive
```
