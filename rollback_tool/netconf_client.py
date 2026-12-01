"""Thin wrapper around ncclient for talking to a Cisco IOS XE device."""

import logging
import time
from typing import Callable, Optional

from lxml import etree
from ncclient import manager

from .xml_utils import NC_NS, parse

log = logging.getLogger(__name__)


class DeviceConnectionError(Exception):
    """Raised when the NETCONF session cannot be opened."""


class NetconfDevice:
    """A NETCONF session to one device. Use it as a context manager:

        with NetconfDevice(host, 830, user, pw) as device:
            data = device.get_running()
    """

    def __init__(
        self,
        host: str,
        port: int,
        username: str,
        password: str,
        timeout: int = 30,
        connect: Callable = manager.connect,
        lock_retry_seconds: float = 60,
        lock_retry_interval: float = 3,
        sleep: Callable[[float], None] = time.sleep,
    ):
        self.host = host
        self.port = port
        self.username = username
        self.password = password
        self.timeout = timeout
        self._connect = connect
        self._mgr = None
        self.lock_retry_seconds = lock_retry_seconds
        self.lock_retry_interval = lock_retry_interval
        self._sleep = sleep

    def __enter__(self) -> "NetconfDevice":
        log.info("Opening NETCONF session to %s:%s", self.host, self.port)
        try:
            self._mgr = self._connect(
                host=self.host,
                port=self.port,
                username=self.username,
                password=self.password,
                hostkey_verify=False,
                device_params={"name": "iosxe"},
                allow_agent=False,
                look_for_keys=False,
                timeout=self.timeout,
            )
        except Exception as exc:  # ncclient raises several transport errors
            raise DeviceConnectionError(
                f"Could not connect to {self.host}:{self.port} - {exc}"
            ) from exc
        return self

    def __exit__(self, exc_type, exc, tb) -> None:
        if self._mgr is not None:
            try:
                self._mgr.close_session()
            except Exception:  # session may already be dead
                pass
            self._mgr = None

    def _require_session(self):
        if self._mgr is None:
            raise DeviceConnectionError("NETCONF session is not open")
        return self._mgr

    def get_running(self, subtree_filter: Optional[str] = None) -> etree._Element:
        """Return the <data> element of the running datastore.

        If subtree_filter is given, only the matching part of the
        configuration is returned.
        """
        mgr = self._require_session()
        flt = ("subtree", subtree_filter) if subtree_filter else None
        reply = mgr.get_config(source="running", filter=flt)
        root = parse(reply.xml)
        data = root.find(f"{{{NC_NS}}}data")
        if data is None:
            data = etree.Element(f"{{{NC_NS}}}data")
        return data

    def edit_running(self, config_xml: str) -> None:
        """Push a <config> payload to the running datastore.

        Raises ncclient.operations.RPCError if the device rejects it.
        """
        mgr = self._require_session()
        waited = 0.0
        while True:
            try:
                mgr.edit_config(target="running", config=config_xml)
                return
            except Exception as exc:
                # After the device rejects a change, IOS XE briefly locks the
                # datastore (session-id 0) while it reverts internally. Any
                # edit during that window fails with <error-tag>in-use</...>.
                if not is_lock_error(exc) or waited >= self.lock_retry_seconds:
                    raise
                log.warning("Datastore is locked by the device; retrying in %ss", self.lock_retry_interval)
                self._sleep(self.lock_retry_interval)
                waited += self.lock_retry_interval


def is_lock_error(exc: Exception) -> bool:
    """True for NETCONF 'in-use' / 'lock-denied' errors (datastore busy)."""
    return getattr(exc, "tag", None) in ("in-use", "lock-denied")
