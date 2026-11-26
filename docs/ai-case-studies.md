# AI porting case studies

These are examples from saved build and target runs. They show what the model proposed and how PortPilot checked it. No paired rules-only and rules-plus-model experiment was run under identical conditions.

## OSQP: a missing source file in the link

The first x86_64 build configured, then failed to link. The catalogue had no matching rule for `osqp_start_interrupt_listener`, `osqp_end_interrupt_listener` or `osqp_is_interrupted`. PortPilot gave the model the symbol definitions in `src/interrupt_unix.c` and `src/interrupt_windows.c`, along with the source selection in `src/CMakeLists.txt`.

The [build diff](../ports/osqp/ai/ai_round1.patch) extended the existing Unix interrupt source selection to this port. The next build succeeded. That result kept the change as a build candidate; it did not establish that the tests could run. The [recipe](../ports/osqp/recipe.json) records two build rounds and the retained AI change.

In [`final1`](../results/target_x86_64_final1.json), one of three entries passed. Both solver tests failed when writing generated files. A [separate test setup change](../ports/osqp/ai/ai_roundt1.patch) gives code generation a path relative to the test working directory and creates the output directories there. [`triage_osqp_1`](../results/target_x86_64_triage_osqp_1.json) recorded three passes. The [published patch](../ports/osqp/osqp.patch) combines both changes.

## Mbed TLS: fix both copies of the test generator

One failure in the staged tests was `Failed to open test file: .\test_suite_aes.cbc.datax`. The generated test code carried the Windows path separator into a target-relative data path. The first patch changed the Mbed TLS framework generator to emit `/` in `DATA_FILE`. Tests using the separate TF-PSA-Crypto generator still had backslashes, so the second patch made the corresponding change there. The [combined diff](../ports/mbedtls/mbedtls.patch) shows both generator edits. Neither changes a test assertion or expected value.

The [saved triage history](../ports/mbedtls/recipe.json) records **0 → 13 → 134 PASS** across `batch3`, `triage_mbedtls_1` and `triage_mbedtls_2` as parsed at the time. The [second triage JSON](../results/target_x86_64_triage_mbedtls_2.json) omitted a PASS for `psa_crypto.persistent-suite` that shared a line with diagnostic output. The [serial log](../results/serial_x86_64_triage_mbedtls_2.log) contains it; reparsing that run gives **135 PASS of 148 reported entries**. The main results table uses the separately selected [`final1`](../results/serial_x86_64_final1.log) snapshot, with **146 PASS of 148** after the same parser correction.

## CivetWeb: target triage returned `UNFIXABLE`

CivetWeb's [published patch](../ports/civetweb/civetweb.patch) includes an earlier architecture-selection change and a later change to use the staged Check test dependency. The earlier change was replayed during the later build and is not a second entry in the [recipe's saved build rounds](../ports/civetweb/recipe.json).

In [`c1`](../results/target_x86_64_c1.json), CivetWeb reported 43 PASS, six FAIL and one TIMEOUT. The failures included public-server and timer tests. The target triage [answer](../ports/civetweb/ai/ai_roundt1_answer.txt) was `UNFIXABLE`, so that round applied no patch. The answer identifies neither a platform defect nor an unfixable library problem. It records that the model offered no fix for the supplied failures.
