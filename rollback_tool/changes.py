"""The configuration changes the tool can apply, and the demo scenarios.

Each ConfigChange carries everything needed to apply it, verify it and
undo it:

  * apply_xml        - the edit-config payload that makes the change
  * snapshot_filter  - subtree filter that fetches the part of the config
                       this change touches (taken before the change)
  * target_xpath     - where the touched element sits inside that snapshot
  * remove_xml       - payload that removes the element if it did not exist
                       before the change
  * expected         - xpath -> value checks proving the change is live

All payloads use the Cisco-IOS-XE-native YANG model.
"""

from dataclasses import dataclass, field
from typing import Dict, List
from xml.sax.saxutils import escape

from .xml_utils import IOS_NS, NC_NS

_CONFIG_OPEN = f'<config xmlns="{NC_NS}" xmlns:nc="{NC_NS}">'
_NATIVE_OPEN = f'<native xmlns="{IOS_NS}">'


def _wrap(body: str) -> str:
    return f"{_CONFIG_OPEN}{_NATIVE_OPEN}{body}</native></config>"


def _filter(body: str) -> str:
    return f"{_NATIVE_OPEN}{body}</native>"


@dataclass
class ConfigChange:
    name: str
    description: str
    apply_xml: str
    snapshot_filter: str
    target_xpath: str
    remove_xml: str
    expected: Dict[str, str] = field(default_factory=dict)


def loopback_change(number: int, ip: str, mask: str, description: str) -> ConfigChange:
    """Create (or update) a Loopback interface with an IPv4 address."""
    entry = (
        f"<name>{number}</name>"
        f"<description>{escape(description)}</description>"
        "<ip><address><primary>"
        f"<address>{ip}</address><mask>{mask}</mask>"
        "</primary></address></ip>"
    )
    return ConfigChange(
        name=f"Loopback{number}",
        description=f"Create Loopback{number} with {ip} {mask}",
        apply_xml=_wrap(f"<interface><Loopback>{entry}</Loopback></interface>"),
        snapshot_filter=_filter(
            f"<interface><Loopback><name>{number}</name></Loopback></interface>"
        ),
        target_xpath=f".//ios:interface/ios:Loopback[ios:name='{number}']",
        remove_xml=_wrap(
            '<interface><Loopback nc:operation="remove">'
            f"<name>{number}</name></Loopback></interface>"
        ),
        expected={
            f".//ios:Loopback[ios:name='{number}']/ios:ip/ios:address/ios:primary/ios:address": ip,
            f".//ios:Loopback[ios:name='{number}']/ios:ip/ios:address/ios:primary/ios:mask": mask,
        },
    )


def banner_change(text: str) -> ConfigChange:
    """Set the MOTD (message of the day) banner."""
    return ConfigChange(
        name="MOTD banner",
        description=f'Set MOTD banner to "{text}"',
        apply_xml=_wrap(f"<banner><motd><banner>{escape(text)}</banner></motd></banner>"),
        snapshot_filter=_filter("<banner><motd/></banner>"),
        target_xpath=".//ios:banner/ios:motd",
        remove_xml=_wrap('<banner><motd nc:operation="remove"/></banner>'),
        expected={".//ios:banner/ios:motd/ios:banner": text},
    )


def static_route_change(prefix: str, mask: str, next_hop: str) -> ConfigChange:
    """Add a static route. next_hop may be an IP or an interface (e.g. Null0)."""
    route_path = "<ip><route><ip-route-interface-forwarding-list>{}</ip-route-interface-forwarding-list></route></ip>"
    entry = (
        f"<prefix>{prefix}</prefix><mask>{mask}</mask>"
        f"<fwd-list><fwd>{next_hop}</fwd></fwd-list>"
    )
    xpath = f".//ios:ip/ios:route/ios:ip-route-interface-forwarding-list[ios:prefix='{prefix}']"
    return ConfigChange(
        name=f"Static route {prefix}",
        description=f"Add static route {prefix} {mask} via {next_hop}",
        apply_xml=_wrap(route_path.format(entry)),
        snapshot_filter=_filter(route_path.format(f"<prefix>{prefix}</prefix>")),
        target_xpath=xpath,
        remove_xml=_wrap(
            "<ip><route>"
            '<ip-route-interface-forwarding-list nc:operation="remove">'
            f"<prefix>{prefix}</prefix><mask>{mask}</mask>"
            "</ip-route-interface-forwarding-list></route></ip>"
        ),
        expected={f"{xpath}/ios:fwd-list/ios:fwd": next_hop},
    )


# ---------------------------------------------------------------------------
# Demo scenarios. Each one is exactly three proposed changes.
# ---------------------------------------------------------------------------

@dataclass(frozen=True)
class LabParams:
    """Numbers that make this team's changes unique on a shared sandbox.

    The DevNet Always-On router is shared by many people, so every team
    should pick its own loopback number and network ID (set in .env).
    """
    loopback_base: int = 810   # uses Loopback<base>, <base+1>, <base+2>
    net_id: int = 81           # uses 10.<net_id>.x.x and 192.168.<net_id>.0/24
    tag: str = "Group-Topic8"  # shows up in descriptions and the banner

    def __post_init__(self):
        if not 1 <= self.net_id <= 254:
            raise ValueError("LAB_NET_ID must be between 1 and 254")
        if self.loopback_base < 0:
            raise ValueError("LAB_LOOPBACK_BASE must be 0 or higher")


def _good_changes(p: LabParams) -> List[ConfigChange]:
    return [
        loopback_change(p.loopback_base, f"10.{p.net_id}.0.1", "255.255.255.255",
                        f"{p.tag} - managed by Rollback Tool"),
        banner_change(f"Authorized access only - {p.tag} change managed by Rollback Tool"),
        static_route_change(f"192.168.{p.net_id}.0", "255.255.255.0", "Null0"),
    ]


def build_scenario(name: str, params: LabParams = LabParams()) -> List[ConfigChange]:
    """Return the three changes for a named scenario."""
    good = _good_changes(params)
    if name == "success":
        return good
    if name == "invalid-mask":
        # Third change uses a non-contiguous mask; IOS XE rejects it.
        return good[:2] + [
            loopback_change(params.loopback_base + 1, f"10.{params.net_id}.1.1", "255.0.255.0",
                            f"{params.tag} - bad mask, should fail"),
        ]
    if name == "overlap":
        # Third change reuses the first loopback's address; IOS XE rejects overlaps.
        return good[:2] + [
            loopback_change(params.loopback_base + 2, f"10.{params.net_id}.0.1", "255.255.255.255",
                            f"{params.tag} - overlapping IP, should fail"),
        ]
    raise ValueError(f"Unknown scenario '{name}'. Choose from: {', '.join(SCENARIOS)}")


def all_managed_changes(params: LabParams = LabParams()) -> List[ConfigChange]:
    """Every config section any scenario can touch (used by --restore)."""
    seen, result = set(), []
    for scenario in SCENARIOS:
        for change in build_scenario(scenario, params):
            if change.name not in seen:
                seen.add(change.name)
                result.append(change)
    return result


SCENARIOS = {
    "success": "All three changes are valid - no rollback expected",
    "invalid-mask": "Change 3 uses an invalid subnet mask - device rejects it, rollback runs",
    "overlap": "Change 3 reuses an IP already in use - device rejects it, rollback runs",
}
