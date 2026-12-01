"""Shared XML helpers and namespaces."""


from lxml import etree

NC_NS = "urn:ietf:params:xml:ns:netconf:base:1.0"
IOS_NS = "http://cisco.com/ns/yang/Cisco-IOS-XE-native"
NSMAP = {"nc": NC_NS, "ios": IOS_NS}
NC_OPERATION = f"{{{NC_NS}}}operation"


def parse(xml_text: str) -> etree._Element:
    """Parse an XML string, ignoring whitespace-only text between tags."""
    parser = etree.XMLParser(remove_blank_text=True)
    return etree.fromstring(xml_text.encode("utf-8"), parser)


def to_pretty_string(element: etree._Element) -> str:
    return etree.tostring(element, pretty_print=True, encoding="unicode")


def normalize(element) -> bytes:
    """Canonical form of an element, used to compare two configs.

    Whitespace and NETCONF operation attributes are ignored so that a
    restored subtree compares equal to its original snapshot.
    """
    if element is None:
        return b""
    return repr(_canonical(element)).encode("utf-8")


def _canonical(node):
    """Prefix-independent form: (namespace+tag, attributes, text, children).

    Two devices (or a device and a file) may write the same namespace with
    different prefixes, e.g. <motd> vs <ns1:motd>; this treats them as equal.
    """
    attrs = tuple(sorted((k, v) for k, v in node.attrib.items() if k != NC_OPERATION))
    text = (node.text or "").strip()
    children = tuple(_canonical(child) for child in node if isinstance(child.tag, str))
    return (node.tag, attrs, text, children)
