"""Tests for the IPv4-preference helper (FR-J2)."""

from __future__ import annotations

import socket
import unittest
from unittest import mock

from api.ai import net


def _v6(addr):
    return (socket.AF_INET6, socket.SOCK_STREAM, 0, "", (addr, 443, 0, 0))


def _v4(addr):
    return (socket.AF_INET, socket.SOCK_STREAM, 0, "", (addr, 443))


class FilterIPv4(unittest.TestCase):
    def test_filters_to_af_inet_when_both_present(self):
        results = [_v6("::1"), _v4("1.2.3.4"), _v6("::2")]
        filtered = net.filter_ipv4(results)
        self.assertEqual(filtered, [_v4("1.2.3.4")])
        self.assertTrue(all(r[0] == socket.AF_INET for r in filtered))

    def test_falls_back_to_all_for_ipv6_only_host(self):
        results = [_v6("::1"), _v6("::2")]
        self.assertEqual(net.filter_ipv4(results), results)


class PreferIPv4(unittest.TestCase):
    def test_opt_out_env_disables(self):
        with mock.patch.dict("os.environ", {net.ALLOW_IPV6_ENV: "1"}, clear=True):
            self.assertFalse(net.prefer_ipv4())

    def test_patch_is_idempotent_and_filters(self):
        original = socket.getaddrinfo

        # Use a REAL function, not a MagicMock: a MagicMock auto-vivifies the
        # idempotency sentinel attribute, which would fool prefer_ipv4 into
        # thinking getaddrinfo is already wrapped and skipping the filter.
        def fake_getaddrinfo(*_a, **_k):
            return [_v6("::1"), _v4("1.2.3.4")]

        try:
            with mock.patch.dict("os.environ", {}, clear=True):
                with mock.patch.object(socket, "getaddrinfo", fake_getaddrinfo):
                    self.assertTrue(net.prefer_ipv4())
                    # Patch again — must not double-wrap.
                    self.assertTrue(net.prefer_ipv4())
                    out = socket.getaddrinfo("example.com", 443)
                    self.assertEqual(out, [_v4("1.2.3.4")])
        finally:
            socket.getaddrinfo = original


if __name__ == "__main__":
    unittest.main()
