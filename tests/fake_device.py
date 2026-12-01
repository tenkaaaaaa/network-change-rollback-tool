"""An in-memory stand-in for an IOS XE router, used by the unit tests.

It understands enough NETCONF edit-config (merge / replace / remove /
delete) and subtree filtering to exercise the real engine code, and it
rejects the same bad inputs a real router would (non-contiguous masks,
overlapping loopback addresses). No network or lab is needed.
"""

import copy
import ipaddress

from lxml import etree

from rollback_tool.xml_utils import IOS_NS, NC_NS, NC_OPERATION, parse

KEY_LEAVES = ("name", "prefix")

STARTING_CONFIG = f"""
<data xmlns="{NC_NS}">
  <native xmlns="{IOS_NS}">
    <hostname>CSR1kv</hostname>
    <interface>
      <GigabitEthernet>
        <name>1</name>
        <description>MGMT - do not touch</description>
      </GigabitEthernet>
    </interface>
  </native>
</data>
"""


class FakeRPCError(Exception):
    """Mimics ncclient.operations.RPCError."""


def _local(el) -> str:
    return etree.QName(el).localname


def _key(el):
    for child in el:
        if _local(child) in KEY_LEAVES and child.text:
            return _local(child), child.text.strip()
    return None


def _match_child(parent, node):
    key = _key(node)
    for cand in parent:
        if cand.tag != node.tag:
            continue
        if key is None or _key(cand) == key:
            return cand
    return None


def _strip_ops(el):
    for node in el.iter():
        node.attrib.pop(NC_OPERATION, None)
    return el


class FakeDevice:
    def __init__(self, config_xml: str = STARTING_CONFIG, fail_on_edit: int = None):
        self.host = "fake-csr1kv"
        self.root = parse(config_xml)
        self.edit_count = 0
        self.fail_on_edit = fail_on_edit  # simulate a failure on the Nth edit
        self.edits = []

    # ----------------------------------------------------------- get-config
    def get_running(self, subtree_filter=None):
        if subtree_filter is None:
            return copy.deepcopy(self.root)
        out = etree.Element(f"{{{NC_NS}}}data")
        self._select(self.root, parse(subtree_filter), out)
        return out

    def _select(self, source_parent, flt, out_parent):
        content = {_local(c): (c.text or "").strip() for c in flt
                   if len(c) == 0 and (c.text or "").strip()}
        selectors = [c for c in flt if len(c) or not (c.text or "").strip()]
        for cand in source_parent:
            if cand.tag != flt.tag:
                continue
            if any((cand.findtext(f"{{{IOS_NS}}}{k}") or "").strip() != v for k, v in content.items()):
                continue
            if not selectors:
                out_parent.append(copy.deepcopy(cand))
                continue
            shell = etree.SubElement(out_parent, cand.tag)
            for leaf_name in content:
                shell.append(copy.deepcopy(cand.find(f"{{{IOS_NS}}}{leaf_name}")))
            for sel in selectors:
                self._select(cand, sel, shell)
            if len(shell) == len(content):  # nothing below matched
                out_parent.remove(shell)

    # ---------------------------------------------------------- edit-config
    def edit_running(self, config_xml: str):
        self.edit_count += 1
        self.edits.append(config_xml)
        if self.fail_on_edit == self.edit_count:
            raise FakeRPCError("simulated device failure")
        candidate = copy.deepcopy(self.root)
        for child in parse(config_xml):
            self._merge(candidate, child)
        self._prune_empty(candidate)
        self._validate(candidate)
        self.root = candidate  # all-or-nothing like a real device

    def _merge(self, target_parent, node):
        op = node.get(NC_OPERATION, "merge")
        existing = _match_child(target_parent, node)
        if op in ("remove", "delete"):
            if existing is None:
                if op == "delete":
                    raise FakeRPCError("data-missing")
                return
            target_parent.remove(existing)
            return
        if op == "replace" or existing is None:
            if existing is not None:
                target_parent.remove(existing)
            target_parent.append(_strip_ops(copy.deepcopy(node)))
            return
        if len(node) == 0:
            existing.text = node.text
            return
        for child in node:
            self._merge(existing, child)

    def _prune_empty(self, parent):
        """Real devices don't report containers that became empty."""
        for child in list(parent):
            self._prune_empty(child)
            if len(child) == 0 and not (child.text or "").strip():
                parent.remove(child)

    # --------------------------------------------------------- validation
    def _validate(self, root):
        seen = {}
        for primary in root.iter(f"{{{IOS_NS}}}primary"):
            ip = primary.findtext(f"{{{IOS_NS}}}address")
            mask = primary.findtext(f"{{{IOS_NS}}}mask")
            try:
                ipaddress.IPv4Network(f"0.0.0.0/{mask}")
            except ValueError:
                raise FakeRPCError(f"inconsistent value: Device refused one or more commands (Bad mask {mask})")
            if ip in seen:
                raise FakeRPCError(f"inconsistent value: {ip} overlaps with existing interface")
            seen[ip] = True
