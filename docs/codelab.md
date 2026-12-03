# Port json-c to QNX 8.0 on Windows

First build json-c and run one test by hand in QEMU. Then use PortPilot to stage and run json-c's CTest suite on a separate VM image. The manual example follows the recorded Windows run, where `test1` exited with code 0 and its output matched `test1.expected`.

In the manual part you write a CMake toolchain file for `qcc`, cross-build json-c and its tests, build a QEMU system image with `mkqnximage` and a test disk with `mkqnx6fsimg`, boot QNX 8.0 and read the verdict from the serial log. The automated part repeats the build from PortPilot's saved recipe and runs all of json-c's CTest entries on the target.

These steps were last run end to end on 2026-12-02, from a fresh clone of PortPilot commit `3676e07` on a Windows host with QNX SDP 8.0 and QEMU. The manual `test1` printed `rc=0 cmp=0` and PASS, and the automated run gave each of json-c's 28 CTest entries the same verdict as the archived run. Later edits to this page added explanations only; its command blocks are the ones that run used.

Install QNX SDP 8.0, QEMU for Windows, Git, CMake 3.21 or later, Ninja and Python 3.10 or later. Put Git, CMake, Ninja and Python on `PATH`. The examples use SDP at `C:\qnx800` and QEMU under `C:\Program Files\qemu`; substitute your installation paths. Start with at least 2 GB free for the manual steps. Allow additional space for PortPilot's second image, test disk and fresh copy of the VM system disk on each target run.

## Manual: build and run `test1` only

### 1. Set up the build shell

Run all host commands in `cmd.exe`. Start in a fresh directory without spaces. Keep this window open so that the SDP environment stays active.

```bat
mkdir C:\build-host\work\manual-json-c
cd /d C:\build-host\work\manual-json-c
call C:\qnx800\qnxsdp-env.bat
qcc -V
where mkqnx6fsimg
```

Look for the `gcc_ntox86_64` compiler configuration in `qcc -V`. The remaining commands build and run for x86_64.

### 2. Write the toolchain file

Save `qnx.nto.toolchain.cmake` in `manual-json-c`. The compile and link flags select the x86_64 target for C and C++, including targets that enable C++ in a subdirectory. The `-D_QNX_SOURCE` flag requests the POSIX and BSD declarations used by this port.

```cmake
foreach(var QNX_HOST QNX_TARGET)
  if("$ENV{${var}}" STREQUAL "")
    message(FATAL_ERROR "${var} is not set; run qnxsdp-env.bat first")
  endif()
  file(TO_CMAKE_PATH "$ENV{${var}}" ${var})
endforeach()
set(CMAKE_SYSTEM_NAME QNX)
set(CMAKE_SYSTEM_PROCESSOR x86_64)
set(CMAKE_C_COMPILER   "${QNX_HOST}/usr/bin/qcc.exe")
set(CMAKE_CXX_COMPILER "${QNX_HOST}/usr/bin/q++.exe")
set(CMAKE_AR     "${QNX_HOST}/usr/bin/ntox86_64-ar.exe"     CACHE FILEPATH "archiver")
set(CMAKE_RANLIB "${QNX_HOST}/usr/bin/ntox86_64-ranlib.exe" CACHE FILEPATH "ranlib")
set(_target "-Vgcc_ntox86_64")
set(CMAKE_C_FLAGS   "${_target} -D_QNX_SOURCE" CACHE STRING "C flags")
set(CMAKE_CXX_FLAGS "${_target} -D_QNX_SOURCE" CACHE STRING "C++ flags")
set(CMAKE_EXE_LINKER_FLAGS    "${_target}" CACHE STRING "exe linker flags")
set(CMAKE_SHARED_LINKER_FLAGS "${_target}" CACHE STRING "shared linker flags")
set(CMAKE_FIND_ROOT_PATH "${QNX_TARGET};${QNX_TARGET}/x86_64")
set(CMAKE_FIND_ROOT_PATH_MODE_PROGRAM NEVER)
set(CMAKE_FIND_ROOT_PATH_MODE_LIBRARY ONLY)
set(CMAKE_FIND_ROOT_PATH_MODE_INCLUDE ONLY)
set(CMAKE_FIND_ROOT_PATH_MODE_PACKAGE ONLY)
```

### 3. Build json-c and its tests

Clone with LF line endings. Several json-c tests use `/bin/sh` scripts, so keep their shebangs free of Windows carriage returns.

```bat
git -c core.autocrlf=false clone -c core.autocrlf=false --depth 1 --branch json-c-0.19-20260627 https://github.com/json-c/json-c.git
cmake -G Ninja -S json-c -B build-x86_64 -DCMAKE_TOOLCHAIN_FILE=%CD%\qnx.nto.toolchain.cmake ^
  -DCMAKE_BUILD_TYPE=Release -DBUILD_TESTING=ON
cmake --build build-x86_64
ntox86_64-readelf -d build-x86_64\tests\test1 | findstr NEEDED
```

The `NEEDED` entries include the json-c soname `libjson-c.so.5`. The test-disk build file below maps that name to the versioned library binary. Check that `build-x86_64\libjson-c.so.5.5.0` is present and non-empty before continuing; `dir build-x86_64\libjson-c.so*` lists the library files with their sizes.

### 4. Build the QEMU system image

```bat
mkdir vm\local\snippets
cd vm
```

Save the hook as `local\snippets\post_start.custom` with LF line endings. It mounts the second disk, runs the test script and powers the VM off.

```sh
if [ -e /dev/hd1 ]; then
    mount -t qnx6 /dev/hd1 /tests
    if [ -x /tests/run.sh ]; then
        /tests/run.sh
        umount /tests
        shutdown -f
    fi
fi
```

```bat
call C:\qnx800\host\common\bin\mkqnximage.bat --force --type=qemu --arch=x86_64 --hostname=qnxtest --ssh-ident=none --data-size=512 --noprompt
```

`output\ifs.bin` is the boot image and `output\disk-qemu.vmdk` describes the system disk. Add `--clean` to the `mkqnximage` command after changing the hook.

### 5. Make the manual test disk

Stay in `vm`. Save this mapping as `tests.build`. If you chose a different working directory, update the four host file paths.

```text
[num_sectors=262144]
[uid=0 gid=0 dperms=777 perms=755]
[type=dir] json-c
run.sh = "C:/build-host/work/manual-json-c/vm/run.sh"
json-c/test1 = "C:/build-host/work/manual-json-c/build-x86_64/tests/test1"
json-c/test1.expected = "C:/build-host/work/manual-json-c/json-c/tests/test1.expected"
json-c/libjson-c.so.5 = "C:/build-host/work/manual-json-c/build-x86_64/libjson-c.so.5.5.0"
```

Save the following as `run.sh` in the same directory (UTF-8 without BOM, LF line endings). It runs only `test1` and prints PASS only when both the program exits successfully and `cmp` finds identical output.

```sh
#!/bin/sh
export LD_LIBRARY_PATH="/tests/json-c:${LD_LIBRARY_PATH:-/proc/boot:/system/lib:/system/lib/dll}"
cd /tests/json-c || exit 1
rc=0
./test1 > /tmp/portpilot-test1.out 2>&1 || rc=$?
cmp_rc=0
cmp /tmp/portpilot-test1.out test1.expected || cmp_rc=$?
printf 'TEST test1 rc=%s cmp=%s\n' "$rc" "$cmp_rc"
if [ "$rc" -eq 0 ] && [ "$cmp_rc" -eq 0 ]; then
    echo 'TEST test1 PASS'
    exit 0
fi
echo 'TEST test1 FAIL'
sed -n '1,20p' /tmp/portpilot-test1.out
exit 1
```

```bat
mkqnx6fsimg tests.build tests.img
```

### 6. Boot and check the verdict

The manual VM uses QEMU's TCG accelerator. Run from `vm`:

```bat
"C:\Program Files\qemu\qemu-system-x86_64.exe" -accel tcg -smp 2 -cpu max -m 2G ^
  -drive file=output\disk-qemu.vmdk,if=ide,index=0 -drive file=tests.img,if=ide,index=1,format=raw ^
  -kernel output\ifs.bin -display none -monitor none -serial file:serial.log -no-reboot
findstr /c:"TEST test1" serial.log
```

QEMU runs without a window and returns when the hook powers the guest off. If it does not return, the hook never reached `shutdown -f`, for example because the test disk did not mount or `run.sh` could not start. Press Ctrl+C in the window to stop QEMU, then read `serial.log`.

A pass reads `TEST test1 rc=0 cmp=0` followed by `TEST test1 PASS`. A nonzero code fails the exercise. If the lines are missing, examine `serial.log` for an earlier mount, script or loader error. An exited VM alone is not a test verdict.

### If the first attempt fails

| Check | What to look at |
|---|---|
| Free disk space | Run `dir C:\build-host\work` and check the bytes free. Make sure the image and test-disk commands completed, especially if `tests.img` or an `output` file is missing or truncated. |
| CRLF or a BOM | If the hook or `/tests/run.sh` did not start, check that both scripts were saved as UTF-8 without BOM and with LF. For the upstream scripts, `git -C ..\json-c ls-files --eol tests` should show LF in the working tree for shell scripts. Use the clone command in step 3 for a fresh checkout. |
| Missing `libjson-c.so.5` | If `serial.log` names this library, check the `NEEDED` entry from step 3, the `json-c/libjson-c.so.5` mapping in `tests.build`, and `LD_LIBRARY_PATH`. Map the versioned binary, not an empty soname placeholder. Recreate `tests.img`. |
| `test1` output differs | Read the printed `cmp` status and the excerpt that follows `TEST test1 FAIL`. Compare the staged expected file with `json-c\tests\test1.expected` from the same tag. |

## Automated: run the staged CTest suite

Use a PortPilot checkout or extract the repository ZIP. A clone keeps LF line endings whatever your Git settings, because the repository's `.gitattributes` turns conversion off. Open `cmd.exe` in the directory that contains PortPilot's `README.md` and `ports` directory. This phase uses its own image and test disk; it does not use `manual-json-c\vm\tests.img`.

```bat
set "PORTPILOT_SDP=C:\qnx800"
set "PORTPILOT_WORK=C:\build-host\work"
set "PORTPILOT_QEMU=C:\Program Files\qemu"
python -m portpilot vm build
python -m portpilot replay json-c
python -m portpilot test json-c --tag json-c-codelab
python -m portpilot report --run json-c-codelab
```

`vm build` should print `mkqnximage x86_64: ok`. Replay reads the [json-c recipe](../ports/json-c/recipe.json) and builds it without an AI stage; it stops if the tag no longer resolves to the commit the recipe pins, and otherwise prints `[json-c] replay built at aa716cd8d663c976b99b0f30f102ee1d8ef63146 (x86_64)`. `test` stages the configured CTest entries that run on the target, then prints `"finished": true`, the counts and a coverage summary with `"unreported": 0` when every staged entry reported a verdict. If `vm build` prints `failed`, the last lines of its `mkqnximage` log follow it; `test` stops with `staging failed` if staging the tests or building the test disk fails. It writes `runs/target_x86_64_json-c-codelab.json` and `runs/target/serial_x86_64_json-c-codelab.log`; `report` links them from `runs/report.html`. Review all verdicts, including any unreported entries. The [archived full run (`final2`)](../results/target_x86_64_final2.json) reported 27 PASS and one FAIL out of 28. The failing entry is `test_json_patch` (exit code 1); the 2026-12-02 run failed it with the same exit code. The single manual `test1` result does not stand in for that suite.
