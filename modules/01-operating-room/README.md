# Module 01: Digital Operating Room

Module 01 simulates a Digital Operating Room.

The four interactive applications use browser interfaces; Patient Sensor remains
headless.

All run commands in this README are launched from the repository root. The project-level `launch.py` script is the runtime entrypoint; there is no module-local launcher in this folder.

## Contents

- [Module Description](#module-description)
- [Setup and Installation](#setup-and-installation)
- [Run the Demo](#run-the-demo)
- [Hands-On: Going Further](#hands-on-going-further)
- [Next Steps](#next-steps)

## Module Description

This module implements 5 interactive Connext applications using the MedTech Reference Architecture to simulate a digital operating room. You can find a diagram below:

![image](../../resource/images/module-01-diagram-digital-OR.svg)

### Patient Sensor

The *Patient Sensor* application's primary function is to publish simulated patient vitals data on Topic `t/Vitals`.

It has no user interface.

### Patient Monitor

The *Patient Monitor* application's primary function is to subscribe to patient vitals data on Topic `t/Vitals`.

It displays the received patient vital data in a browser as live patient-monitor waveforms.

### Arm

The *Arm* application's primary function is to simulate a surgical robot with 5 motors: Base, Shoulder, Elbow, Wrist, and Hand. It receives commands on Topic `t/MotorControl` to control the movement of the individual motors.

It displays motor angles and a robotic-arm visualization in the browser.

### Arm Controller

The *Arm Controller* application's primary function is to send motor-movement commands on Topic `t/MotorControl`.

It presents buttons to administer *Arm* motor commands, and shows an "Alerts" panel to display observed events.

### Orchestrator

The *Orchestrator* application primarily acts as a system application state observer and controller. It detects the presence and current status of other system applications on Topics `t/DeviceHeartbeat` and `t/DeviceStatus`, respectively. It can also command device-level actions, such as "Start" or "Shut Down" on Topic `t/DeviceCommand`.

It displays current device statuses, presents buttons to administer device commands, and shows an "Alerts" panel to display observed events.

## Setup and Installation

Complete the shared setup in the upstream [Quick Start](https://github.com/rticommunity/rticonnextdds-medtech-reference-architecture/blob/main/README.md#quick-start) section. That covers prerequisites, environment setup, the project-level build, and security artifact generation.

Module-specific notes:

- If you plan to use secure mode, make sure the security artifacts from the upstream Quick Start have been generated.
- There is no module-local build or launch script; use the project-level `build.py` and `launch.py` scripts from the repository root.

## Run the Demo

> Important: Run the commands below from the repository root. `launch.py` lives at the project root and is the single runtime entrypoint for this project.

### 1. Launch the applications

Run operating room applications from the repository root:

```bash
# From the repository root
python3 launch.py 01-operating-room
```

To run with security enabled, use the `-s` option:

```bash
# From the repository root
python3 launch.py 01-operating-room -s
```

*This script does the following:*

1. Set `NDDS_QOS_PROFILES` environment variable to load the appropriate XML configuration files (QoS Profiles, Domains, DomainParticipants).

2. Launch the application executables.

3. Print and open the four browser interfaces (ports 8090-8093). Add
   `--no-browser` to print the URLs without opening tabs.

Closing a browser tab does not terminate a device. Use the Orchestrator's
shutdown command or stop the launcher with `Ctrl-C`; restart the scenario to
relaunch a stopped process.

*Note, applications can be launched individually by name, e.g. `python3 launch.py 01-operating-room Arm PatientMonitor`. Refer to [module.json](./module.json) for the list of available app names and QoS configuration.*

### 2. Observe the application behavior

Observe and play around with the interactive operating room applications. The following are some ideas to get started:

- From the *Orchestrator* application, send a "PAUSE" command to the *Patient Sensor* Medical Device. Observe the effect in the *Patient Monitor* GUI application. Resume the *Patient Sensor* by sending a "START" command.
- From the *Arm Controller* application, click "STOP ALL" to send a command and stop all *Arm* motors. Observe the effect in the *Arm* GUI application. Resume just the *Elbow* motor by clicking the respective "AUTO" button in the *Arm Controller* application. While the *Wrist* motor is still stopped, increment or decrement its angle by clicking the respective "+" or "-" buttons in the *Arm Controller* application. Resume all *Arm* motors by clicking "PLAY ALL".
- Ungracefully terminate the *Arm* application using `kill -9 "$(pgrep -f 'Arm[.]py')"`. Observe the missed-heartbeat message in the *Orchestrator* event log.
- Initiate a graceful remote shutdown of the *Arm Controller* by sending the appropriate command from the *Orchestrator*. Observe the effect of the *Arm Controller* application.

### 3. Kill the applications

Press `Ctrl-C` in the terminal where `launch.py` is running to terminate all application processes.

## Hands-On: Going Further

Here are a few hands-on exercises to demonstrate use cases of Connext features in this module.

### 1. Application Presence Detection

The module uses a 200 ms ***Deadline QoS*** period for DataWriters and DataReaders on the *t/DeviceHeartbeat* Topic to detect when applications are no longer active. Specifically, the DataWriters and DataReaders use a 200 ms Deadline period. This means if the *Orchestrator* application does not receive a *t/DeviceHeartbeat* within 200 ms, it will log an entry, such as the following, to its event log:

```text
DeviceType::PATIENT_MONITOR  is no longer sending heartbeats. Updating Status to OFF.
```

Each of the four web UIs waits 100 ms after its HTTP state poll finishes before polling again. For Orchestrator, this affects how quickly the browser displays the alert, not when DDS detects the missed deadline.

Let's try testing how modifying QoS Profiles can adjust system behavior without modifying any application logic.

1. Kill all active operating room applications.

2. Increase the `<datareader_qos>` Deadline period in QoS Profile *DataFlow::Heartbeat* in [Qos.xml](../../system_arch/qos/Qos.xml) to **5 seconds**.

   *Note, you should undo this configuration change after completing this demonstration.*

    ```xml
    <deadline>
      <period>
        <sec>5</sec>
        <nanosec>0</nanosec>
      </period>
    </deadline>
    ```

3. Relaunch the operating room applications.

4. While monitoring the *Orchestrator* event log, ungracefully terminate the *Patient Monitor* using `kill -9 "$(pgrep -f 'PatientMonitor[.]py')"`.

   >**Observe:** You should see the alert mentioned above logged approximately 5 seconds after the last *Patient Monitor* heartbeat.

5. Undo the QoS change to revert to the recommended configuration.

### 2. Content Filters

The module uses Content-Filtered Topics for DataReaders in all applications that subscribe to the *t/DeviceCommand* Topic. This allows the *Orchestrator* application to use a single Topic to publish device-specific commands. This allows the subscribing application logic to not have to check if the device command is relevant before processing it.

For example, the *Patient Monitor* application uses a `device = 'PATIENT_MONITOR'` filter expression for its DataReader subscribed to the *t/DeviceCommand* Topic.

Let's try testing how removing a content filter can adjust system behavior without modifying any application logic.

1. Kill all active operating room applications.

2. Comment out the `<content_filter>` tag and contained content within it, for *dr/DeviceCommand* under *dp/PatientMonitor* in [ParticipantLibrary.xml](../../system_arch/xml_app_creation/ParticipantLibrary.xml).

   *Note, you should undo this configuration change after completing this demonstration.*

3. Relaunch the operating room applications.

4. While monitoring both the *Arm Controller* and *Patient Monitor* application windows, send a "Shut Down" command from the *Orchestrator* application **for the *Arm Controller* application only**.

   >**Observe:** You should see both the *Arm Controller* and *Patient Monitor* applications shut down and exit. This is because the *Patient Monitor* is no longer configured to receive only device commands for Patient Monitor apps but any app.

5. Undo the Content Filter change to revert to the recommended configuration.

## Next Steps

Check out [Module 02: RTI Recording Service & RTI Replay Service](../02-record-playback/), which builds upon the applications from this module to show how data can be recorded from and replayed to the same applications.

Check out [Module 03: Remote Teleoperation with RTI Real-Time WAN Transport](../03-remote-teleoperation/), which builds upon the applications from this module to show how applications can be deployed remotely and integrate seamlessly over the Wide Area Network (WAN).

See the upstream [Hands-On: Architecture](https://github.com/rticommunity/rticonnextdds-medtech-reference-architecture/blob/main/README.md#hands-on-architecture) section to learn more about the system architecture.
