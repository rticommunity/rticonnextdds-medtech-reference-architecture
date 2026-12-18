#!/usr/bin/env python3
#
# (c) 2025-2026 Copyright, Real-Time Innovations, Inc. (RTI) All rights reserved.
#
# RTI grants Licensee a license to use, modify, compile, and create derivative
# works of the software solely for use with RTI Connext DDS.  Licensee may
# redistribute copies of the software provided that all such copies are
# subject to this license. The software is provided "as is", with no warranty
# of any type, including any warranty for fitness for any purpose. RTI is
# under no obligation to maintain or support the software.  RTI shall not be
# liable for any incidental or consequential damages arising out of the use or
# inability to use the software.

"""Generate DDS Security artifacts for the reference architecture.

Usage::

    # Generate all security artifacts (keys, certs, signed XML)
    python3 setup_security.py

    # Re-generate even if artifacts already exist
    python3 setup_security.py --force

    # (Maintainer-only) Scaffold the directory tree from templates.
    # Run this once when adding new CAs, identities, or domain scopes,
    # then hand-edit the generated config/XML files as needed before
    # committing them to the repo.
    python3 setup_security.py --scaffold

    # Generate QoS XML files with fully resolved absolute paths
    python3 setup_security.py --generate-resolved-qos

Prerequisite: ``NDDSHOME`` must be set to the Connext installation path.
"""

import argparse
import logging
import re
import shutil
import subprocess
from pathlib import Path
from xml.sax.saxutils import escape

from runtime_bundle import bundle_files, deployment_name, stage_bundle
from security_tree import (
    CA,
    App,
    DomainScope,
    Governance,
    Identity,
    Module,
    Permissions,
    PskSeed,
    SecurityTree,
    TopicRule,
    detect_connext_version,
    scaffold_tree,
)

SECURITY_DIR = Path(__file__).parent.resolve()

# ---------------------------------------------------------------------------
# Certificate authorities
# ---------------------------------------------------------------------------

TRUSTED_ROOT_CA = CA(name="TrustedRootCa")
TRUSTED_PERMISSIONS_CA = CA(name="TrustedPermissionsCa", issuer=TRUSTED_ROOT_CA)
TRUSTED_IDENTITY_CA = CA(name="TrustedIdentityCa", issuer=TRUSTED_ROOT_CA)

ROUTED_TOPICS = [
    "t/device/status",
    "t/device/heartbeat",
    "t/robot/arm/control",
    "t/robot/tool/control",
    "t/robot/arm/status",
    "t/robot/arm/telemetry",
    "t/device/command",
    "t/patient/vitals",
]

# ---------------------------------------------------------------------------
# Domain scopes (governance + permissions)
# ---------------------------------------------------------------------------

OPERATIONAL_DOMAIN = DomainScope(
    name="OperationalDomain",
    governance=Governance(
        name="OperationalDomain",
        issuer=TRUSTED_PERMISSIONS_CA,
        # Explicitly NONE: the reference architecture does not protect
        # discovery or liveliness metadata (already protected through RTPS
        # ENCRYPT_WITH_ORIGIN_AUTHENTICATION).
        discovery_protection_kind="NONE",
        liveliness_protection_kind="NONE",
        rtps_protection_kind="ENCRYPT_WITH_ORIGIN_AUTHENTICATION",
        rtps_psk_protection_kind="ENCRYPT",
        topic_rules=[
            TopicRule(
                topic_expression="t/patient/vitals",
                metadata_protection_kind="ENCRYPT",
            ),
            TopicRule(
                topic_expression="t/robot/arm/control",
                metadata_protection_kind="ENCRYPT",
            ),
            TopicRule(
                topic_expression="t/robot/tool/control",
                metadata_protection_kind="ENCRYPT",
            ),
            TopicRule(
                topic_expression="t/robot/arm/status",
                metadata_protection_kind="ENCRYPT",
            ),
            TopicRule(
                topic_expression="t/robot/arm/telemetry",
                metadata_protection_kind="ENCRYPT",
            ),
            TopicRule(
                topic_expression="DDS:Security:LogTopicV2",
                enable_write_access_control=False,
                metadata_protection_kind="SIGN",
                data_protection_kind="ENCRYPT",
            ),
            TopicRule(topic_expression="*"),
        ],
    ),
    psk_seeds=[
        PskSeed(filename="OperationalDomain.psk"),
    ],
    permissions=[
        Permissions(
            name="Arm",
            issuer=TRUSTED_PERMISSIONS_CA,
            publish_topics=[
                "t/robot/arm/status",
                "t/robot/arm/telemetry",
                "t/device/status",
                "t/device/heartbeat",
                "DDS:Security:LogTopicV2",
            ],
            subscribe_topics=[
                "t/robot/arm/control",
                "t/robot/tool/control",
                "t/device/command",
            ],
        ),
        Permissions(
            name="ArmController",
            issuer=TRUSTED_PERMISSIONS_CA,
            publish_topics=[
                "t/robot/arm/control",
                "t/robot/tool/control",
                "t/device/status",
                "t/device/heartbeat",
                "DDS:Security:LogTopicV2",
            ],
            subscribe_topics=[
                "t/device/command",
                "t/robot/arm/status",
                "t/robot/arm/telemetry",
            ],
        ),
        Permissions(
            name="Orchestrator",
            issuer=TRUSTED_PERMISSIONS_CA,
            publish_topics=["t/device/command", "DDS:Security:LogTopicV2"],
            subscribe_topics=["t/device/status", "t/device/heartbeat"],
        ),
        Permissions(
            name="PatientMonitor",
            issuer=TRUSTED_PERMISSIONS_CA,
            publish_topics=[
                "t/device/status",
                "t/device/heartbeat",
                "DDS:Security:LogTopicV2",
            ],
            subscribe_topics=["t/device/command", "t/patient/vitals"],
        ),
        Permissions(
            name="PatientSensor",
            issuer=TRUSTED_PERMISSIONS_CA,
            publish_topics=[
                "t/patient/vitals",
                "t/device/status",
                "t/device/heartbeat",
                "DDS:Security:LogTopicV2",
            ],
            subscribe_topics=["t/device/command"],
        ),
        Permissions(
            name="SecureLogReader",
            issuer=TRUSTED_PERMISSIONS_CA,
            publish_topics=[],
            subscribe_topics=["DDS:Security:LogTopicV2"],
        ),
        # Read-only system observer: may subscribe to any topic, may publish
        # to none. The committed SystemObserver.xml is hand-edited to grant
        # subscribe on all topics/partitions (<topic>*</topic>), mirroring the
        # SecureLogReader pattern; publish is intentionally empty.
        Permissions(
            name="SystemObserver",
            issuer=TRUSTED_PERMISSIONS_CA,
            publish_topics=[],
            subscribe_topics=["*"],
        ),
        Permissions(
            name="Test",
            issuer=TRUSTED_PERMISSIONS_CA,
            publish_topics=[],
            subscribe_topics=["t/patient/vitals", "t/device/status"],
        ),
        Permissions(
            name="RecordingService",
            issuer=TRUSTED_PERMISSIONS_CA,
            publish_topics=[],
            subscribe_topics=[
                "t/robot/arm/control",
                "t/robot/tool/control",
                "t/patient/vitals",
            ],
        ),
        Permissions(
            name="ReplayService",
            issuer=TRUSTED_PERMISSIONS_CA,
            publish_topics=[
                "t/robot/arm/control",
                "t/robot/tool/control",
                "t/patient/vitals",
            ],
            subscribe_topics=[],
        ),
        Permissions(
            name="RsActiveLan",
            issuer=TRUSTED_PERMISSIONS_CA,
            publish_topics=ROUTED_TOPICS,
            subscribe_topics=ROUTED_TOPICS,
        ),
        Permissions(
            name="RsPassiveLan",
            issuer=TRUSTED_PERMISSIONS_CA,
            publish_topics=ROUTED_TOPICS,
            subscribe_topics=ROUTED_TOPICS,
        ),
    ],
)

TELEOP_WAN_DOMAIN = DomainScope(
    name="TeleopWanDomain",
    governance=Governance(
        name="TeleopWanDomain",
        issuer=TRUSTED_PERMISSIONS_CA,
        # Explicitly NONE: the reference architecture does not protect
        # discovery or liveliness metadata (already protected through RTPS
        # ENCRYPT_WITH_ORIGIN_AUTHENTICATION).
        discovery_protection_kind="NONE",
        liveliness_protection_kind="NONE",
        rtps_protection_kind="ENCRYPT_WITH_ORIGIN_AUTHENTICATION",
        rtps_psk_protection_kind="ENCRYPT",
        # WAN governance protects ALL topics with topic-level insider
        # protection: a catch-all "*" rule with metadata_protection_kind=ENCRYPT
        # encrypts the submessage metadata of every topic, so only
        # participants with matching permissions can decrypt it. This is
        # stricter than the OperationalDomain (LAN) governance, which only
        # applies metadata ENCRYPT to t/patient/vitals and t/robot/arm/control.
        #
        # Rule order matters: DDS evaluates topic rules first-match, top-down,
        # so the specific DDS:Security:LogTopicV2 rule must precede the "*"
        # catch-all or it would be shadowed (and the secure log would lose its
        # SIGN metadata / ENCRYPT data protection).
        topic_rules=[
            TopicRule(
                topic_expression="DDS:Security:LogTopicV2",
                enable_write_access_control=False,
                metadata_protection_kind="SIGN",
                data_protection_kind="ENCRYPT",
            ),
            TopicRule(
                topic_expression="*",
                metadata_protection_kind="ENCRYPT",
            ),
        ],
    ),
    permissions=[
        Permissions(
            name="RsActiveWan",
            issuer=TRUSTED_PERMISSIONS_CA,
            publish_topics=ROUTED_TOPICS,
            subscribe_topics=ROUTED_TOPICS,
        ),
        Permissions(
            name="RsPassiveWan",
            issuer=TRUSTED_PERMISSIONS_CA,
            publish_topics=ROUTED_TOPICS,
            subscribe_topics=ROUTED_TOPICS,
        ),
        Permissions(
            name="RsCloudWan",
            issuer=TRUSTED_PERMISSIONS_CA,
            publish_topics=ROUTED_TOPICS,
            subscribe_topics=ROUTED_TOPICS,
        ),
    ],
    psk_seeds=[
        # PSK seed for the WAN (TeleopWanDomain) domain.
        # Loaded by CDS and all WAN RS participants via
        # dds.sec.crypto.rtps_psk_secret_passphrase = file:<scope>/TeleopWanDomain.psk
        # Increment 'id' on every rotation (never reuse).
        # Valid range: 0-4294967295 for 7.7.x (0-254 for 7.3.x).
        PskSeed(filename="TeleopWanDomain.psk"),
    ],
)

# ---------------------------------------------------------------------------
# Modules (applications + participant identities)
# ---------------------------------------------------------------------------

OPERATING_ROOM = Module(
    name="operating-room",
    apps=[
        App(name="Arm", identities=[Identity(name="Arm", issuer=TRUSTED_IDENTITY_CA)]),
        App(
            name="ArmController",
            identities=[Identity(name="ArmController", issuer=TRUSTED_IDENTITY_CA)],
        ),
        App(
            name="Orchestrator",
            identities=[
                Identity(name="Orchestrator", issuer=TRUSTED_IDENTITY_CA),
                Identity(name="SecureLogReader", issuer=TRUSTED_IDENTITY_CA),
            ],
        ),
        App(
            name="PatientMonitor",
            identities=[Identity(name="PatientMonitor", issuer=TRUSTED_IDENTITY_CA)],
        ),
        App(
            name="PatientSensor",
            identities=[Identity(name="PatientSensor", issuer=TRUSTED_IDENTITY_CA)],
        ),
        App(
            name="SystemObserver",
            identities=[Identity(name="SystemObserver", issuer=TRUSTED_IDENTITY_CA)],
        ),
        App(name="Test", identities=[Identity(name="Test", issuer=TRUSTED_IDENTITY_CA)]),
    ],
)

RECORD_PLAYBACK = Module(
    name="record-playback",
    apps=[
        App(
            name="RecordingService",
            identities=[Identity(name="RecordingService", issuer=TRUSTED_IDENTITY_CA)],
        ),
        App(
            name="ReplayService",
            identities=[Identity(name="ReplayService", issuer=TRUSTED_IDENTITY_CA)],
        ),
    ],
)

REMOTE_TELEOP = Module(
    name="remote-teleop",
    apps=[
        App(
            name="RsActiveLan",
            identities=[Identity(name="RsActiveLan", issuer=TRUSTED_IDENTITY_CA)],
        ),
        App(
            name="RsActiveWan",
            identities=[Identity(name="RsActiveWan", issuer=TRUSTED_IDENTITY_CA)],
        ),
        App(
            name="RsPassiveLan",
            identities=[Identity(name="RsPassiveLan", issuer=TRUSTED_IDENTITY_CA)],
        ),
        App(
            name="RsPassiveWan",
            identities=[Identity(name="RsPassiveWan", issuer=TRUSTED_IDENTITY_CA)],
        ),
        App(
            name="RsCloudWan",
            identities=[Identity(name="RsCloudWan", issuer=TRUSTED_IDENTITY_CA)],
        ),
    ],
)

# ---------------------------------------------------------------------------
# Security tree
# ---------------------------------------------------------------------------

SECURITY_TREE = SecurityTree(
    certificate_authorities=[
        TRUSTED_ROOT_CA,
        TRUSTED_PERMISSIONS_CA,
        TRUSTED_IDENTITY_CA,
    ],
    domain_scopes=[OPERATIONAL_DOMAIN, TELEOP_WAN_DOMAIN],
    modules=[OPERATING_ROOM, RECORD_PLAYBACK, REMOTE_TELEOP],
    org_name="Company Name",
    country="US",
    state="CA",
    email_domain="company_name.com",
)


QOS_DIR = SECURITY_DIR.parent / "qos"

# QoS XML files to process when --generate-resolved-qos is used
_QOS_FILES_TO_RESOLVE = [
    "SecureAppsQos.xml",
    "SecureExternalAppsQos.xml",
]

# Regex matching the <configuration_variables> block that defines
# RTI_SECURITY_ARTIFACTS_DIR (including surrounding whitespace).
_CONFIG_VARS_RE = re.compile(
    r"\n\s*<configuration_variables>.*?</configuration_variables>\n",
    re.DOTALL,
)


def generate_resolved_qos(
    security_dir: Path, artifacts: Path, deployment: str, force: bool = False
) -> None:
    """Generate QoS XML files with $(RTI_SECURITY_ARTIFACTS_DIR) resolved to absolute paths.

    Reads each source file from the qos/ directory, replaces the variable
    reference with the absolute security directory path, removes the
    <configuration_variables> block (no longer needed), and writes the
    result to <security_dir>/resolved_qos/.

    Existing files are skipped unless ``force`` is True.
    """
    log = logging.getLogger(__name__)
    out_dir = security_dir / "resolved_qos"
    out_dir.mkdir(parents=True, exist_ok=True)

    abs_security_path = escape(artifacts.as_posix())
    written_count = 0
    skipped_count = 0

    for filename in _QOS_FILES_TO_RESOLVE:
        src = QOS_DIR / filename
        if not src.is_file():
            log.warning("QoS source file not found, skipping: %s", src)
            continue

        content = src.read_text()

        # Replace the variable reference with the absolute path
        content = content.replace("$(RTI_SECURITY_ARTIFACTS_DIR)", abs_security_path)
        content = content.replace("$(RTI_SECURITY_DEPLOYMENT_NAME)", deployment)
        content = content.replace("$(RTI_SECURITY_LAN_DOMAIN_DIR)", "0")
        content = content.replace("$(RTI_SECURITY_LAN_DOMAIN_TAG)", "")
        content = content.replace("$(RTI_SECURITY_LAN_BASE)", "CommonSecurityConfig")
        content = content.replace("$(RTI_SECURITY_WAN_DOMAIN_DIR)", "1")
        content = content.replace("$(RTI_SECURITY_WAN_DOMAIN_TAG)", "")
        content = content.replace("$(RTI_SECURITY_WAN_BASE)", "CommonSecurityConfig")

        # Remove the <configuration_variables> block since paths are now absolute
        content = _CONFIG_VARS_RE.sub("\n", content)

        dest = out_dir / filename
        if dest.exists() and not force:
            log.warning(
                "Resolved QoS file already exists, skipping: %s - remove the file or "
                "use --force to regenerate",
                dest,
            )
            skipped_count += 1
            continue

        dest.write_text(content)
        log.info("Resolved QoS file written: %s", dest)
        written_count += 1

    print(
        f"Resolved QoS generation complete: {written_count} written, "
        f"{skipped_count} skipped; output directory: {out_dir}"
    )


def prepare_workspace(workspace: Path) -> None:
    """Copy only committed-style policy inputs, never issued credentials."""
    for folder, suffix in (("ca", ".cnf"), ("identity", ".cnf"), ("domain_scope", ".xml")):
        for source in (SECURITY_DIR / folder).rglob(f"*{suffix}"):
            target = workspace / source.relative_to(SECURITY_DIR)
            if target == source or target.exists():
                continue
            target.parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(source, target)


def main():
    parser = argparse.ArgumentParser(
        description="Generate DDS Security artifacts for the reference architecture."
    )
    operations = parser.add_mutually_exclusive_group()
    operations.add_argument(
        "--scaffold",
        action="store_true",
        help="(Maintainer-only) Scaffold the directory tree from templates.",
    )
    parser.add_argument(
        "--force",
        action="store_true",
        help="Re-generate artifacts even if they already exist.",
    )
    parser.add_argument("--strict", action="store_true", help="Promote warnings to fatal errors.")
    operations.add_argument(
        "--status",
        action="store_true",
        help="Report certificate expiry status and exit.",
    )
    parser.add_argument(
        "--warn-days",
        type=int,
        default=30,
        help="Days-to-expiry warning threshold for --status (default: 30).",
    )
    parser.add_argument(
        "-v",
        "--verbose",
        action="count",
        default=0,
        help="Increase logging verbosity (-v=INFO, -vv=DEBUG).",
    )
    parser.add_argument(
        "--connext-version",
        help="Override Connext version (e.g. '7.5.0'). "
        "Auto-detected from rti.connextdds if not set.",
    )
    operations.add_argument(
        "--generate-resolved-qos",
        action="store_true",
        help="Generate QoS XML files (SecureAppsQos.xml, SecureExternalAppsQos.xml) "
        "with $(RTI_SECURITY_ARTIFACTS_DIR) resolved to absolute paths. "
        "Output is written to a 'resolved_qos' subfolder under the security directory. "
        "Existing files are skipped unless --force is set.",
    )
    operations.add_argument("--stage", action="store_true", help="Stage existing issued material.")
    parser.add_argument(
        "--workspace",
        type=Path,
        default=SECURITY_DIR,
        help="Issuance workspace; defaults to the legacy local workspace.",
    )
    parser.add_argument(
        "--artifacts",
        type=Path,
        default=SECURITY_DIR.parents[1] / ".medtech/local/artifacts",
        help="Runtime bundle directory; publication never overwrites it.",
    )
    parser.add_argument("--deployment", type=deployment_name, default="local")
    args = parser.parse_args()
    workspace = args.workspace.resolve()
    artifacts = args.artifacts.resolve() if not args.artifacts.is_symlink() else args.artifacts

    level = (logging.WARNING, logging.INFO, logging.DEBUG)[min(args.verbose, 2)]
    logging.basicConfig(level=level, format="%(levelname)s: %(message)s")

    if args.connext_version:
        SECURITY_TREE.connext_version = tuple(int(x) for x in args.connext_version.split("."))
    else:
        detected = detect_connext_version()
        SECURITY_TREE.connext_version = detected
        logging.getLogger(__name__).info(
            "Detected Connext version: %s", ".".join(str(x) for x in detected)
        )

    if args.status:
        SECURITY_TREE.check_status(root=workspace, warn_days=args.warn_days)
    elif args.scaffold:
        scaffold_tree(
            SECURITY_TREE,
            root=workspace,
            strict=args.strict,
            templates_dir=SECURITY_DIR / "templates",
        )
        print(f"Security directory tree scaffolded under {workspace}")
    elif args.generate_resolved_qos:
        generate_resolved_qos(workspace, artifacts, args.deployment, force=args.force)
    elif args.stage:
        files = bundle_files(
            SECURITY_TREE,
            workspace,
            TRUSTED_IDENTITY_CA,
            args.deployment,
            {OPERATIONAL_DOMAIN.name: 0, TELEOP_WAN_DOMAIN.name: 1},
        )
        changed = stage_bundle(files, artifacts)
        print(f"{'Staged' if changed else 'Already staged'} runtime bundle: {artifacts}")
    else:
        prepare_workspace(workspace)
        summary = SECURITY_TREE.generate_artifacts(
            root=workspace, force=args.force, strict=args.strict
        )
        print(
            "Security artifact generation complete: "
            f"{summary['total_generated']} generated, "
            f"{summary['total_skipped']} skipped, "
            f"{summary['warnings']} validation warning(s)."
        )
        print(
            "Breakdown: "
            f"CA certs {summary['ca_certs_generated']} "
            f"generated/{summary['ca_certs_skipped']} skipped; "
            f"signed governance {summary['signed_governance_generated']}"
            f"/{summary['signed_governance_skipped']}; "
            f"signed permissions {summary['signed_permissions_generated']}"
            f"/{summary['signed_permissions_skipped']}; "
            f"identity certs {summary['identity_certs_generated']}"
            f"/{summary['identity_certs_skipped']}; "
            f"PSK seeds {summary['psk_seeds_generated']}"
            f"/{summary['psk_seeds_skipped']}."
        )


if __name__ == "__main__":
    try:
        main()
    except subprocess.CalledProcessError as e:
        print(f"Command failed with exit code {e.returncode}")
        print("STDOUT:", e.stdout)
        print("STDERR:", e.stderr)
        raise
    except (OSError, ValueError) as e:
        raise SystemExit(str(e)) from e
