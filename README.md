# PortPilot

PortPilot is a host tool for cross-building open-source C and C++ libraries and running their own CTest entries on a QNX target. It records the build options, source changes and target verdicts so a second developer can review or replay a port.

When an industrial controller runs QNX for its real-time control loop, its OPC UA, TLS and messaging code still comes from open-source projects. Before the controller team rolls out an OPC UA library update, it can test the new library on its deployment OS while hardware integration is still pending. In PortPilot's recorded QNX 8.0 x86_64 QEMU run, **open62541 passed 127 of 146 test entries**. The other 18 failed and one timed out. Those results give the team a list to investigate before taking the update to hardware.

A second check, run on 2026-12-02, exercised OPC UA inside one QNX guest with its network adapter disabled. The open62541 tutorial server exposed an Int32 variable, and two client processes connected to it in turn over the loopback address. The first read 43, wrote 71 and read it back; the second read 71 and restored 43. Upstream's two read/write suites then passed 23 and 25 checks with no failures or errors. [Run the OPC UA loopback example](examples/open62541-loopback/README.md).

Neither run shows whether the controller meets real-time deadlines or whether OPC UA works across the full deployment network.

**Recorded coverage: 23 ports built for both x86_64 and Arm (aarch64le); 17 ran on x86_64 QEMU. Arm was build-only.**

- QNX version: QNX SDP 8.0, QNX OS 8.0.0
- Target: x86_64 QEMU, with a system image built by `mkqnximage --type=qemu`
- Toolchain: `qcc` (GCC 12.2.0), CMake and Ninja

Of the 23 libraries, only libzmq, GoogleTest and Check had a recipe in the public [qnx-ports build files](https://github.com/qnx-ports/build-files) when they were checked on 2026-11-03.

## Where to see the QNX connection

- [`portpilot/scaffold.py`](portpilot/scaffold.py): the CMake toolchain file that drives QNX SDP 8.0's `qcc` and `q++` for x86_64 or aarch64le.
- [`portpilot/vm.py`](portpilot/vm.py) and [`vm/post_start.custom`](vm/post_start.custom): the QNX 8.0 QEMU image built with `mkqnximage`, and the boot hook that runs the staged tests and powers the guest off.
- [`portpilot/target.py`](portpilot/target.py): the QNX6 test disk built with `mkqnx6fsimg`, the script the guest runs (one `PPTEST` line per test; `pidin` for hangs, the `dumper` core file and `slog2info` for crashes) and the parser for its serial output.
- [`results/`](results/): the guest serial logs (`serial_x86_64_*.log`) and the verdicts parsed from them.
- [`examples/open62541-loopback/`](examples/open62541-loopback/README.md): an OPC UA server and two clients on one QNX 8.0 guest.

## Quickstart

### Inspect a replay without the SDP

From the PortPilot checkout, use Python 3.10 or later. This works on macOS and does not contact a build host or a model:

```sh
python3 -m portpilot replay osqp --plan
```

The plan identifies the [OSQP recipe](ports/osqp/recipe.json) and [saved patch](ports/osqp/osqp.patch), including the upstream ref and the x86_64 build options. Compare it with the [recorded OSQP run](results/target_x86_64_triage_osqp_1.json) and its [serial log](results/serial_x86_64_triage_osqp_1.log). To regenerate the [recorded HTML report](results/report.html) offline, run `python3 -m portpilot report --recorded`. The other commands need the Windows build host; on any other computer they stop with a message that says so.

### Build and test on Windows

Install QNX SDP 8.0, QEMU for Windows, Git, CMake 3.21 or later, Ninja and Python 3.10 or later. Put Git, CMake, Ninja and Python on `PATH`. Some other recipes also need a host C compiler or Perl. Git for Windows' default `core.autocrlf=true` does not convert line endings in this repository: [`.gitattributes`](.gitattributes) keeps the patches and guest scripts byte for byte. In an ordinary `cmd.exe` window, go to the PortPilot checkout and set the paths for your installation. Use a dedicated work directory without spaces; PortPilot resets its upstream checkouts and rebuilds its build directories on replay.

```bat
set "PORTPILOT_SDP=C:\qnx800"
set "PORTPILOT_WORK=C:\build-host\work"
set "PORTPILOT_QEMU=C:\Program Files\qemu"
python -m portpilot vm build
python -m portpilot replay osqp
python -m portpilot replay json-c
python -m portpilot test osqp json-c --tag demo
python -m portpilot report --run demo
```

Open `runs/report.html` for this run. Replay builds and installs recipe dependencies first, applies the published patch if there is one, and uses the saved flags for the selected CPU. It never invokes a model or the fix catalogue. The historical recipes name upstream release tags; replay records the resolved commit and verifies it when a recipe includes an expected commit. The json-c and open62541 recipes pin the commits their tags resolved to in the 2026-12-02 runs. To build the Arm recipe, add `--cpu aarch64le` to `replay` and omit the target test step.

The [Windows codelab](docs/codelab.md) walks through manually building and running one json-c test, then running the full staged CTest suite with PortPilot. On 2026-12-02 it was run again from a fresh clone of commit `3676e07`: the manual `test1` passed, and each of the 28 staged entries got the same verdict as in the archived run (27 PASS, one FAIL). PortPilot can also drive a Windows build host from a separate computer; see [`host.py`](portpilot/host.py) for the worker configuration.

## How it works

1. **Build** (`port`). Provide an upstream URL and tag. The build loop matches compiler and linker diagnostics to [porting rules](portpilot/fixes.py), such as adding `-D_QNX_SOURCE`, linking `-lsocket` or `-lregex`, or staging a byte-order header. The linker launcher can pass the object list to `ld` in a response file on Windows.
2. **Propose a patch** (`port --ai N`, optional). Once catalogue fixes run out, the model gets the project's errors and the relevant source. For undefined symbols, it also gets the defining files and the build rules that select them. PortPilot filters diagnostics that point into SDP files. A diff that advances the build is a **build candidate**. Build progress does not establish a target test result.
3. **Run on the target** (`test`). PortPilot reads CTest's list, stages the executables, libraries and test data on a QNX6 disk, and attaches it to the VM. The [boot hook](vm/post_start.custom) runs the tests and shuts down. Serial `PPTEST` markers carry `PASS`, `FAIL`, `TIMEOUT` or `SKIP`. Reports flag any staged test without a verdict. For crashes or hangs, the runner can capture `pidin`, `dumper` and `slogger2` diagnostics.
4. **Review a target fix** (`triage`, optional). Start with a complete, unfiltered baseline recorded by the current runner. A candidate is automatically accepted only if the same set reports a verdict for every staged test, prior PASSes hold, and PASS increases without new disabled or skipped tests. Assertion, expectation and test or build infrastructure changes go to manual review. A rejected trial is reverted and the baseline is rebuilt.
5. **Save the evidence** (`report`, `export`). The report shows one target run per port, identified by tag and, in new runs, a run ID and settings. `export` saves the recipe, final source diff and AI records from a work directory.

The optional model stages use the Claude Code CLI by default. See [`agent.py`](portpilot/agent.py) for OpenAI-compatible endpoint settings. The [AI case studies](docs/ai-case-studies.md) trace the recorded OSQP, Mbed TLS and CivetWeb decisions.

## Results

The selected runs report **1,433 PASS, 43 FAIL, 13 TIMEOUT and 273 SKIP** across **1,762 CTest entries**. Six ports have no target run. `SKIP` is a verdict from a run, while `Not run` means there is no target run for that port. `Unreported` counts staged entries without a verdict; it is zero in the selected runs. Two open62541 code-generator checks were host-only and excluded from the 146 staged entries.

Each row uses one run from [the selection file](results/selection.json). The JSON files retain the original parser output. The current parser also reads the PASS markers that shared diagnostic lines in Mbed TLS (`final1`) and nng (`n2`); the table reflects those recorded markers. No tests were rerun to produce these counts. The nng run used the `select` poller recorded in its recipe.

The demo video's **20 ports and 1,130 of 1,469 passing entries** are counts at recording time. The table and [HTML report](results/report.html) reflect the evidence now in the repository.

The build history contains eight AI candidate changes kept for build progress. Seven appear in the saved recipe build rounds; an earlier CivetWeb architecture-selection change was replayed and is folded into the [CivetWeb patch](ports/civetweb/civetweb.patch). The count does not represent target acceptances.

<!-- results:begin -->
| Port | x86_64 | aarch64le | PASS | FAIL | TIMEOUT | SKIP | Unreported | Target run (JSON · serial) | Recipe / patch |
|---|---|---|---:|---:|---:|---:|---:|---|---|
| backward-cpp `v1.6` | built | built | 5 | 0 | 0 | 0 | 0 | [final1](results/target_x86_64_final1.json) · [serial](results/serial_x86_64_final1.log) | [recipe](ports/backward-cpp/recipe.json) · [patch](ports/backward-cpp/backward-cpp.patch) |
| check `0.15.2` | built | built | — | — | — | — | — | Not run | [recipe](ports/check/recipe.json) · [patch](ports/check/check.patch) |
| civetweb `v1.16` | built | built | 43 | 6 | 1 | 0 | 0 | [c1](results/target_x86_64_c1.json) · [serial](results/serial_x86_64_c1.log) | [recipe](ports/civetweb/recipe.json) · [patch](ports/civetweb/civetweb.patch) |
| cmocka `cmocka-2.0.2` | built | built | — | — | — | — | — | Not run | [recipe](ports/cmocka/recipe.json) · no patch |
| cyclonedds `11.0.1` | built | built | — | — | — | — | — | Not run | [recipe](ports/cyclonedds/recipe.json) · [patch](ports/cyclonedds/cyclonedds.patch) |
| fmt `12.2.0` | built | built | 20 | 1 | 0 | 0 | 0 | [final1](results/target_x86_64_final1.json) · [serial](results/serial_x86_64_final1.log) | [recipe](ports/fmt/recipe.json) · no patch |
| googletest `v1.17.0` | built | built | — | — | — | — | — | Not run | [recipe](ports/googletest/recipe.json) · no patch |
| json-c `json-c-0.19-20260627` | built | built | 27 | 1 | 0 | 0 | 0 | [final2](results/target_x86_64_final2.json) · [serial](results/serial_x86_64_final2.log) | [recipe](ports/json-c/recipe.json) · no patch |
| libarchive `v3.8.11` | built | built | 860 | 8 | 0 | 269 | 0 | [triage_libarchive_1](results/target_x86_64_triage_libarchive_1.json) · [serial](results/serial_x86_64_triage_libarchive_1.log) | [recipe](ports/libarchive/recipe.json) · [patch](ports/libarchive/libarchive.patch) |
| libcbor `v0.14.0` | built | built | 28 | 0 | 0 | 0 | 0 | [fw2](results/target_x86_64_fw2.json) · [serial](results/serial_x86_64_fw2.log) | [recipe](ports/libcbor/recipe.json) · no patch |
| libcoap `v4.3.5` | built | built | — | — | — | — | — | Not run | [recipe](ports/libcoap/recipe.json) · no patch |
| libzmq `v4.3.5` | built | built | 110 | 3 | 4 | 4 | 0 | [final1](results/target_x86_64_final1.json) · [serial](results/serial_x86_64_final1.log) | [recipe](ports/libzmq/recipe.json) · no patch |
| mbedtls `v4.2.0` | built | built | 146 | 1 | 1 | 0 | 0 | [final1](results/target_x86_64_final1.json) · [serial](results/serial_x86_64_final1.log) | [recipe](ports/mbedtls/recipe.json) · [patch](ports/mbedtls/mbedtls.patch) |
| msgpack-c `c-7.0.2` | built | built | 5 | 0 | 0 | 0 | 0 | [fw2](results/target_x86_64_fw2.json) · [serial](results/serial_x86_64_fw2.log) | [recipe](ports/msgpack-c/recipe.json) · no patch |
| nng `v2.1.0` | built | built | 54 | 4 | 6 | 0 | 0 | [n2](results/target_x86_64_n2.json) · [serial](results/serial_x86_64_n2.log) | [recipe](ports/nng/recipe.json) · [patch](ports/nng/nng.patch) |
| open62541 `v1.5.10` | built | built | 127 | 18 | 1 | 0 | 0 | [o2](results/target_x86_64_o2.json) · [serial](results/serial_x86_64_o2.log) | [recipe](ports/open62541/recipe.json) · [patch](ports/open62541/open62541.patch) |
| osqp `v1.0.0` | built | built | 3 | 0 | 0 | 0 | 0 | [triage_osqp_1](results/target_x86_64_triage_osqp_1.json) · [serial](results/serial_x86_64_triage_osqp_1.log) | [recipe](ports/osqp/recipe.json) · [patch](ports/osqp/osqp.patch) |
| paho-mqtt-c `v1.3.16` | built | built | — | — | — | — | — | Not run | [recipe](ports/paho-mqtt-c/recipe.json) · no patch |
| ruckig `v0.19.4` | built | built | 1 | 0 | 0 | 0 | 0 | [final1](results/target_x86_64_final1.json) · [serial](results/serial_x86_64_final1.log) | [recipe](ports/ruckig/recipe.json) · no patch |
| spdlog `v1.17.0` | built | built | 1 | 0 | 0 | 0 | 0 | [final1](results/target_x86_64_final1.json) · [serial](results/serial_x86_64_final1.log) | [recipe](ports/spdlog/recipe.json) · no patch |
| uriparser `uriparser-1.0.3` | built | built | 1 | 0 | 0 | 0 | 0 | [fw2](results/target_x86_64_fw2.json) · [serial](results/serial_x86_64_fw2.log) | [recipe](ports/uriparser/recipe.json) · no patch |
| wolfssl `v5.9.4-stable` | built | built | 2 | 0 | 0 | 0 | 0 | [final1](results/target_x86_64_final1.json) · [serial](results/serial_x86_64_final1.log) | [recipe](ports/wolfssl/recipe.json) · [patch](ports/wolfssl/wolfssl.patch) |
| yaml-cpp `yaml-cpp-0.9.0` | built | built | 0 | 1 | 0 | 0 | 0 | [final1](results/target_x86_64_final1.json) · [serial](results/serial_x86_64_final1.log) | [recipe](ports/yaml-cpp/recipe.json) · no patch |
<!-- results:end -->

## Limits of the recorded runs

- Only CMake projects are driven end to end. `detect.py` recognises other build systems but does not build them.
- The recorded QEMU setup used TCG and loopback only. It did not cover real-time deadlines or full network behaviour. A failure or timeout identifies a project test to investigate; it does not identify the cause on its own.
- GoogleTest, cmocka and Check were built for use as test dependencies. Paho MQTT C had no broker test run; Cyclone DDS was built without its host IDL compiler; libcoap was built without its CUnit tests.

## How it was made

PortPilot was written during the QNX Global Hackathon with two AI coding assistants: Claude Code, and OpenAI Codex, which made the 2026-11-26 revision (replay, target acceptance rules, results reconciliation and the codelab rewrite) and the 2026-12-02 OPC UA loopback example. The AI stages saved their prompts, answers and diffs under `ports/<name>/ai/`. These are historical records; the current acceptance rules do not retroactively classify those runs.

## Licence

PortPilot is MIT licensed. The patches in `ports/` apply to their upstream projects and fall under those projects' licences. No QNX SDP files are included in this repository.
