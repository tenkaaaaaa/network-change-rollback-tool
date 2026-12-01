"""Automated Network Change Rollback Tool.

Backs up a device's running-config over NETCONF, applies three proposed
configuration changes, and automatically rolls the device back to its
original state if any change fails. Every run is logged locally and
reported to a Webex Teams room.
"""

__version__ = "0.1.0"
