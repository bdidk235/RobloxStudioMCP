"""`extended_studio_identity` must name the Studio it answered for.

Why: the echo was `studio_id or studio.studio_id`, and `studio_id` on that
object is only ever the id a caller *pinned* - `resolve_studio_id()` resolves
per call and never caches, by design. With exactly one Studio attached, which
is the common case, the tool answered a perfectly good identity and preceded it
with `"studio_id": null`. Measured 2026-11-24 against a live Studio.

So the assertion is not "the tool returns a studio_id" but "the id is the one
that answered": the fake advertises one Studio and records the calls, and the
payload must carry that id rather than null.
"""

import json
import sys
import os
import unittest
from unittest import mock

_ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, os.path.join(_ROOT, 'python', 'src'))

from roblox_studio_mcp import extended_server as es  # noqa: E402
from roblox_studio_mcp.types import CallToolResult  # noqa: E402


class _OneStudioClient:
    """Speaks only `list_roblox_studios`, which is all the echo needs."""

    def __init__(self, studios):
        self.studios = studios
        self.calls = []

    async def call_tool(self, name, arguments):
        self.calls.append((name, dict(arguments or {})))
        if name != 'list_roblox_studios':
            raise AssertionError('unexpected tool call: %s' % name)
        return CallToolResult.from_dict(
            {'content': [{'type': 'text', 'text': json.dumps({'studios': self.studios})}]}
        )


class StudioIdentityEcho(unittest.IsolatedAsyncioTestCase):
    async def test_an_auto_resolved_read_names_the_studio(self):
        client = _OneStudioClient([{'id': 'sid-1', 'name': 'Place1'}])
        seen = []

        async def _read(studio, with_datamodel=False):
            # The read must already hold the resolved id, or the echo and the
            # identity can name different Studios.
            seen.append((studio.studio_id, with_datamodel))
            ident = {'debug_id': '0_206778', 'name': 'Place1'}
            return (ident, 'Edit') if with_datamodel else ident

        with mock.patch(
            'roblox_studio_mcp.extended.registry.read_in_band_identity', _read
        ):
            out = await es._call_studio_identity(client, {})
        payload = json.loads(out['content'][0]['text'])
        self.assertEqual(payload['studio_id'], 'sid-1')
        self.assertEqual(payload['identity']['debug_id'], '0_206778')
        self.assertEqual(seen, [('sid-1', True)], 'the read must run on a pinned Studio and ask which datamodel answered')
        self.assertEqual(
            [c[0] for c in client.calls],
            ['list_roblox_studios'],
            'one lookup, shared by the echo and the read',
        )

    async def test_a_pinned_id_is_echoed_without_resolving(self):
        client = _OneStudioClient([])
        with mock.patch(
            'roblox_studio_mcp.extended.registry.read_in_band_identity',
            mock.AsyncMock(return_value=(None, None)),
        ):
            out = await es._call_studio_identity(client, {'studio_id': 'sid-9'})
        payload = json.loads(out['content'][0]['text'])
        self.assertEqual(payload['studio_id'], 'sid-9')
        self.assertEqual(client.calls, [], 'a pinned id must not trigger a lookup')


if __name__ == '__main__':
    unittest.main()