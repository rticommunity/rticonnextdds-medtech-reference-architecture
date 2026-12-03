# Run the Digital Operating Room locally

Start with the [demo overview](../README.md). Run the commands below from the reference architecture repository root on the `rti-cloud-eval/main` branch.

## Start the demo

You need a licensed RTI Connext Professional 7.7.0 installation with target libraries, a C++ compiler, CMake, Git, and Python 3.10 or later compatible with the installed Connext Python wheel. Make that interpreter available as `python3`, then source the SDK's `rtisetenv_<arch>.bash`.

Install precompiled cpp-httplib and `pkg-config` (on Ubuntu 24.04: `sudo apt install libcpp-httplib-dev pkg-config`).

```sh
git clone --branch rti-cloud-eval/main https://github.com/rticommunity/rticonnextdds-medtech-reference-architecture.git
cd rticonnextdds-medtech-reference-architecture
```

This branch is the entire workspace checkout; do not clone the helper or initialize a nested reference-architecture submodule. The branch must be published before the clone command is available remotely.

```sh
./medtech.sh build           # Optional; start also runs the build
./medtech.sh start --vscode   # Desktop VS Code and Node.js/npm required
# Or use local browser tabs instead:
./medtech.sh start --web
```

To try DDS Security on a desktop installation with the Security Plugins and OpenSSL tools, use `./medtech.sh start --vscode --secure` for a first launch. If the demo is already running, run `./medtech.sh build --secure` to prepare the demo credentials, then `./medtech.sh restart --vscode --secure` to switch modes. Do not use these credentials in production.

All starts run in the background after readiness checks. Use `./medtech.sh stop`; closing the terminal or a standalone browser tab does not stop the demo. Use `./medtech.sh restart` with your display and security flags to reload runtime XML without rebuilding. After changing C++ code or DDS types, run `./medtech.sh build` before restarting. Run `./medtech.sh --help` for options.

## Explore

1. **Follow live vitals.** In Orchestrator select **Patient Sensor**, click **Pause**, and watch the Patient Monitor stop receiving fresh data. Click **Start** to resume.
2. **Move the simulated arm.** Click **AUTO** on one joint in Arm Controller and watch the Arm panel. Click it again or use **Stop All**. Use **+** and **−** to jog a joint.
3. **Observe and recover a device.** In the VS Code grid, close the Arm device tab and watch Orchestrator mark Arm offline while the other devices keep running. Select **Arm** and click **Start** to reopen it. In browser mode, use Orchestrator **Shut Down** to observe the offline state and restart the whole demo with the terminal command.
4. **Read the shared model.** Open [Types.xml](../system_arch/Types.xml) and [Qos.xml](../system_arch/qos/Qos.xml) in this checkout. Trace the C++ publisher and Python subscriber, the arm control topic, and the heartbeat deadline and device-addressed commands in the [Module 01 guide](../modules/01-operating-room/README.md).
