# RTI Edge Provisioning Service

EPS is an opt-in provider for Modules 01–03. The local OpenSSL provider remains
the default. Use Connext 7.7.0.2 and `rticloud` 0.6.x (commands checked with
0.6.1). The previous Module 01 qualification used Connext 7.7.0 and `rticloud`
0.5.2. The new combination and service modules need live EPS qualification.
Use an active test EPS instance and an authorized Cloud operator.
See [RTI's Edge Provisioning tutorial](https://community.rti.com/static/documentation/developers/learn/connext-cloud-edge-provisioning.html)
for CLI installation and sign-in.

## Maintainer: configure the service once

Run `rticloud configure` to select the region, then `rticloud login`. For
automation, supply an authorized service-account API key as
`CONNEXT_CLOUD_API_KEY` through your secret manager instead of logging in.
Use `--non-interactive` to prevent login prompts. A valid saved login takes
precedence over the key. A service account authenticates the operator;
`service create` creates the provisioning service, not an account or API key.

From the repository root in Bash, set `SERVICE` to a unique test service name.
Skip creation for an existing service. Creation is asynchronous; repeat the
query until the service is active and note its ID as `SERVICE_ID`.

```bash
MEDTECH_EPS_NAME=mtra-v2-eps
rticloud edge-provisioning service create --name "$MEDTECH_EPS_NAME"
rticloud edge-provisioning service query --name "$MEDTECH_EPS_NAME"
```

Use a tagged Full Security domain template to avoid replacing the default
domain `0` template.

```bash
MEDTECH_EPS_NAME=mtra-v2-eps
MEDTECH_EPS_POLICY=system/security/domain_scope/OperationalDomain
MEDTECH_EPS_DOMAIN_TAG=medtech-or
rticloud edge-provisioning governance-template create \
  --service "$MEDTECH_EPS_NAME" --name medtech-or-governance \
  --governance-file "$MEDTECH_EPS_POLICY/governance/OperationalDomain/OperationalDomain.xml"
rticloud edge-provisioning domain-template create \
  --service "$MEDTECH_EPS_NAME" --domain-id 0 --domain-tag $MEDTECH_EPS_DOMAIN_TAG --security-mode full \
  --governance-template medtech-or-governance

for role in Arm ArmController Orchestrator PatientSensor PatientMonitor SecureLogReader; do
  rticloud edge-provisioning permissions-template create \
    --service "$MEDTECH_EPS_NAME" --name "medtech-or-$role" \
    --permissions-file "$MEDTECH_EPS_POLICY/permissions/$role/$role.xml"
  rticloud edge-provisioning participant-template create \
    --service "$MEDTECH_EPS_NAME" --name "$role" --permissions-ref "medtech-or-$role"
done
rticloud edge-provisioning domain-template list --service "$MEDTECH_EPS_NAME"
rticloud edge-provisioning participant-template list --service "$MEDTECH_EPS_NAME"
```

Verify the listed template IDs and bindings. EPS signs the distributed files and
binds grants to the enrolled identity, domain/tag, and validity period. Keep the
committed rules as the policy source. Do not substitute `permissions-allow-all`.

## Edge operator: enroll the deployment

Set `SERVICE_ID` and `DOMAIN_TEMPLATE_ID` to the values reported by the test
service (`domain-template list` shows the template ID). Each host should use a
distinct deployment name. Keep the following credentials outside source control.

From the repository root, set these variables in the shell that will launch MedTech:

```bash
umask 077
export MEDTECH_EPS_ARTIFACTS_DIR="$PWD/.medtech/eps/artifacts"
export MEDTECH_EPS_DEPLOYMENT_NAME=or-station-01
export MEDTECH_EPS_DOMAIN_TAG=medtech-or
MEDTECH_EPS_NAME=mtra-v2-eps
```

From the repository root in an authenticated agent terminal with the same
variables, enroll the roles. The agent stores its state in `.connext/` at the
repository root; it is excluded from Git and Docker build contexts.

```bash
umask 077
mkdir -p "$MEDTECH_EPS_ARTIFACTS_DIR"
for role in Arm ArmController Orchestrator PatientSensor PatientMonitor SecureLogReader; do
  rticloud edge-sync agent enroll \
    --service "$MEDTECH_EPS_NAME" \
    --connext-dir "$MEDTECH_EPS_ARTIFACTS_DIR" \
    --deployment-name "$MEDTECH_EPS_DEPLOYMENT_NAME" \
    --domain-tpl-id "0:$MEDTECH_EPS_DOMAIN_TAG" \
    --participant-tpl-id "$role"
done
```

In the same authenticated agent terminal with the variables configured, start the agent.
Leave it running to renew certificates and permissions automatically. The
examples assume participant template IDs match role names; use the listed
IDs if different.

```bash
rticloud edge-sync agent \
  --service "$MEDTECH_EPS_NAME" \
  --deployment-name "$MEDTECH_EPS_DEPLOYMENT_NAME" \
  --connext-dir "$MEDTECH_EPS_ARTIFACTS_DIR"
```

From the repository root, with the three `MEDTECH_EPS_*` variables set:

```bash
python medtech.py up --scenario or-all --security --provider eps --ui-mode native
```

Use `run` instead of `up` when already built, or `run --explain` for a no-spawn
check. The launcher checks readable, nonempty files before setup/build or launch.
It does not verify signatures, certificate expiry, or policy compatibility;
Connext performs authentication and access control at runtime.
It does not run `rticloud`, change files, or fall back to local credentials.
Open the printed URLs and follow the [operator run card](OPERATOR.md).

### Check renewal

Keep the agent connected and clocks synchronized. Managed LAN and WAN Full
Security participants poll files every second. Keep key revisions enabled
(the 7.7.0.2 default). Live renewal requires the same certificate subject and
public key and unchanged permissions rules. Restart after policy changes.

From the repository root, compare these dates before and after renewal:

```bash
role_dir="$MEDTECH_EPS_ARTIFACTS_DIR/0.$MEDTECH_EPS_DOMAIN_TAG/$MEDTECH_EPS_DEPLOYMENT_NAME/PatientSensor"
openssl x509 -in "$role_dir/identity.crt" -noout -dates
openssl smime -verify -partial_chain -purpose any -in "$role_dir/permissions.p7s" \
  -CAfile "$role_dir/../../permissions_ca.crt" | grep not_after
```

Confirm both expirations advance and the monitor still receives fresh vitals
past the original expiry without restarting either app. File updates alone
do not prove live reload. This renewal test has not yet been qualified on EPS.

Stop the demo and the agent separately with Ctrl-C in their terminals. To resume,
restart the agent in the same directory; use the existing enrollment. Automatic
renewal and revocation behavior has not been qualified for this demo.

## Module 02: record and replay

Use the same tagged LAN domain template as Module 01. Import the committed
`RecordingService` and `ReplayService` grants from `OperationalDomain` by adding
the two names to the maintainer's role loop. Enroll the service role you will run
in the same LAN template as the operating-room apps. Recording and replay have
separate identities and permissions; do not share a more permissive identity.

```bash
python medtech.py run --scenario record --security --provider eps
# Stop recording before starting replay.
python medtech.py run --scenario replay --security --provider eps
```

See the [Module 02 guide](../modules/02-record-playback/README.md) for recording
and replay controls. The launcher checks only the roles each scenario starts.

## Module 03: remote teleoperation

Use the [WAN scenario guide](../modules/03-remote-teleoperation/README.md) to
choose hosts and configure the transport. Create a second **Full Security**
template for domain `1` with tag `medtech-wan`, using the committed
[TeleopWanDomain policy](../system/security/domain_scope/TeleopWanDomain/).
Use the same upload/create commands as for LAN, with a different governance
template name, and enroll only the roles for each host:

| App | LAN domain `0` | WAN domain `1` |
| --- | --- | --- |
| Active Routing Service | `RsActiveLan` | `RsActiveWan` |
| Passive Routing Service | `RsPassiveLan` | `RsPassiveWan` |
| Cloud Routing Service (relay scenario) | — | `RsCloudWan` |
| Cloud Discovery Service | — | Shared WAN PSK files only |

Use the proper domain template ID in each enrollment command. Keep both domain
trees under one artifact root on hosts that use both, and use the same local
deployment name for that host's LAN and WAN participants. WAN peers and Cloud
Discovery Service must use the same WAN PSK set. CDS does not need a Full
Security identity; deliver just the current and extra WAN PSK files to the CDS
host through your approved secret distribution process, or use the agent's
local WAN artifacts if CDS is colocated with an enrolled WAN participant.
Do not copy another host's identity key to provide CDS with the PSKs.

```bash
export MEDTECH_EPS_WAN_DOMAIN_TAG=medtech-wan
python medtech.py run --scenario teleop-or-side --security --provider eps
# On the controller host, use --scenario teleop-controller-side instead.
# On the cloud host, select the services used by your topology:
python medtech.py run 03-remote-teleoperation CdsCloud --security --provider eps
```

Set the root and deployment variables from the enrollment section on each
host; set the LAN tag on hosts with LAN participants. CDS-only launch uses the
WAN PSK files regardless of the deployment name. Do not assume that running
processes reload keys when the agent replaces files.

## Module 04: local only

Use `--provider local` for this walkthrough. Its deliberately separate trust
states are not ordinary enrolled roles in the trusted EPS deployment.
