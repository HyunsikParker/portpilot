# Read and write an OPC UA variable on QNX

This example runs the open62541 v1.5.10 tutorial server and two client processes in one QNX 8.0 x86_64 guest. QEMU starts with its network adapter disabled. Both clients use the loopback address.

The server exposes an Int32 variable named `the.answer`. The first client reads 43, writes 71 and reads it back. After that client exits, the second one connects, reads 71, restores 43 and checks the restored value. Two upstream read/write suites run after the server stops. [Upstream server source](https://github.com/open62541/open62541/blob/93c3bdfc9ea4718b503c6cbf57876237addd0f2c/examples/tutorial_server_variable.c)

## Build the client

Start `cmd.exe` in the PortPilot checkout. Use the Windows tools from the [codelab](../../docs/codelab.md). The repository's `.gitattributes` keeps the shell scripts in LF in any clone. If your SDP, QEMU or PortPilot work directory is elsewhere, set the corresponding variable before running these commands.

```bat
if not defined PORTPILOT_SDP set "PORTPILOT_SDP=C:\qnx800"
if not defined PORTPILOT_QEMU set "PORTPILOT_QEMU=C:\Program Files\qemu"
if not defined PORTPILOT_WORK set "PORTPILOT_WORK=%USERPROFILE%\portpilot"
set "PP_REPO=%CD%"
set "PP_DEMO=%CD%\examples\open62541-loopback"
set "PP_SRC=%PORTPILOT_WORK%\open62541"
set "PP_BUILD=%PORTPILOT_WORK%\build_open62541_x86_64"
call "%PORTPILOT_SDP%\qnxsdp-env.bat"
```

The example uses PortPilot's x86_64 open62541 build with examples and tests enabled. If you have not built the recipe in this work directory, run `python -m portpilot replay open62541` now.

Use a new directory for the client and its disposable guest disks. Set `PP_GUEST` to choose a different location.

```bat
if not defined PP_GUEST set "PP_GUEST=%PORTPILOT_WORK%\opcua-loopback"
mkdir "%PP_GUEST%"
cd /d "%PP_GUEST%"
qcc -Vgcc_ntox86_64 -std=gnu99 -D_QNX_SOURCE -include "%PP_SRC%\deps\open62541_queue.h" ^
  -I"%PP_SRC%\include" -I"%PP_SRC%\plugins\include" -I"%PP_BUILD%\src_generated" ^
  "%PP_DEMO%\probe.c" "%PP_BUILD%\bin\libopen62541.a" ^
  -L"%PORTPILOT_WORK%\qnx_stubs\x86_64" -lpthread -lrt -lm -lsocket -o probe
```

## Run the guest

```bat
mkdir local\snippets
copy /b "%PP_REPO%\vm\post_start.custom" local\snippets\post_start.custom
copy /b "%PP_DEMO%\run.sh" run.sh
copy /b "%PP_DEMO%\fixture.build" fixture.build
copy /b "%PP_BUILD%\bin\examples\tutorial_server_variable" tutorial_server_variable
copy /b "%PP_BUILD%\bin\tests\check_server_client_readwrite" check_server_client_readwrite
copy /b "%PP_BUILD%\bin\tests\check_client_highlevel_readwrite" check_client_highlevel_readwrite
copy /b "%PORTPILOT_WORK%\stage\x86_64\usr\lib\libcheck.so.0.15.2" libcheck.so.0.15.2
call "%PORTPILOT_SDP%\host\common\bin\mkqnximage.bat" --force --type=qemu --arch=x86_64 --hostname=qnxtest --ssh-ident=none --data-size=512 --noprompt
mkqnx6fsimg fixture.build fixture.img
"%PORTPILOT_QEMU%\qemu-system-x86_64.exe" -accel tcg -smp 2 -cpu max -m 2G -nic none ^
  -drive file=output\disk-qemu.vmdk,if=ide,index=0 -drive file=fixture.img,if=ide,index=1,format=raw ^
  -kernel output\ifs.bin -display none -monitor none -serial file:serial.log -no-reboot
findstr /c:"OPCUA " /c:"Checks:" serial.log
```

The last verdict should read `OPCUA RESULT PASS`. The two upstream suites passed 23 and 25 checks, respectively, with zero failures or errors. Both suites also appear in the [146-entry test run](../../results/target_x86_64_o2.json).
