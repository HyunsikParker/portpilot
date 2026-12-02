#!/bin/sh
cd /tests || exit 1
export LD_LIBRARY_PATH="/tests/lib:${LD_LIBRARY_PATH:-/proc/boot:/system/lib:/system/lib/dll}"
export TMPDIR=/tmp
echo 'OPCUA GUEST BEGIN'
./tutorial_server_variable > /tmp/opcua-server.log 2>&1 &
server=$!
./probe write > /tmp/opcua-write.log 2>&1
first=$?
grep '^OPCUA ' /tmp/opcua-write.log
echo "OPCUA CLIENT write rc=$first"
second=125
if [ "$first" -eq 0 ]; then
    ./probe restore > /tmp/opcua-restore.log 2>&1
    second=$?
    grep '^OPCUA ' /tmp/opcua-restore.log
fi
echo "OPCUA CLIENT restore rc=$second"
if [ "$first" -ne 0 ] || [ "$second" -ne 0 ]; then
    tail -n 12 /tmp/opcua-server.log
    tail -n 12 /tmp/opcua-write.log
fi
kill -TERM "$server" 2>/dev/null
i=0
while kill -0 "$server" 2>/dev/null && [ "$i" -lt 10 ]; do
    sleep 1
    i=$((i+1))
done
if kill -0 "$server" 2>/dev/null; then kill -KILL "$server"; fi
wait "$server" 2>/dev/null

passed_suites=0
for test in check_server_client_readwrite check_client_highlevel_readwrite; do
    "./$test" > "/tmp/$test.log" 2>&1
    rc=$?
    summary=$(grep 'Checks:' "/tmp/$test.log" | tail -n 1)
    printf '%s\n' "$summary"
    echo "OPCUA UPSTREAM $test rc=$rc"
    if [ "$rc" -eq 0 ] && printf '%s\n' "$summary" | grep -Eq '100%: Checks: [1-9][0-9]*, Failures: 0, Errors: 0'; then
        passed_suites=$((passed_suites+1))
    else
        tail -n 10 "/tmp/$test.log"
    fi
done
if [ "$first" -eq 0 ] && [ "$second" -eq 0 ] && [ "$passed_suites" -eq 2 ]; then
    echo 'OPCUA RESULT PASS'
    exit 0
fi
echo 'OPCUA RESULT FAIL'
exit 1
