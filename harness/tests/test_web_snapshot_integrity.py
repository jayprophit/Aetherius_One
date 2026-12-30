"""Local read-only web snapshot consistency; not an authenticated service test."""
import json
import http.client
from http.server import HTTPServer
import threading
from pathlib import Path
import tempfile
import unittest

from web import app


class WebSnapshotIntegrityTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name)
        self.dashboard = self.root / 'dashboard'
        self.dashboard.mkdir()
        self.mission = self.dashboard / 'mission.json'

    def request(self, path):
        code, ct, body = app.route('GET', path, str(self.root))
        self.assertEqual(ct, 'application/json')
        return code, json.loads(body)

    def test_missing_and_invalid_snapshot_are_distinct(self):
        self.assertEqual(self.request('/api/snapshot.json')[0], 404)
        status, health = self.request('/api/health')
        self.assertEqual((status, health['status']), (200, 'no-snapshot'))
        self.mission.write_text('{"incomplete":', encoding='utf-8')
        self.assertEqual(self.request('/api/snapshot.json'),
                         (503, {'error': 'invalid or unreadable snapshot'}))
        status, health = self.request('/api/health')
        self.assertEqual((status, health['status'], health['generated_at']),
                         (503, 'invalid-snapshot', None))

    def test_snapshot_rejects_wrong_shape_duplicate_and_nonfinite_data(self):
        for raw in ('[1]', '{}', '{"generated_at": 0}',
                    '{"generated_at":"not-a-date"}',
                    '{"generated_at":"2026-12-30T00:00:00"}',
                    '{"generated_at":"2026-12-30T00:00:00Z","generated_at":"2026-12-30T01:00:00Z"}',
                    '{"generated_at":"2026-12-30T00:00:00Z","number":NaN}',
                    '{"generated_at":"2026-12-30T00:00:00Z","number":1e999}',
                    '{"generated_at":"2026-12-30T00:00:00Z","nested":{"a":1,"a":2}}'):
            with self.subTest(raw=raw):
                self.mission.write_text(raw, encoding='utf-8')
                self.assertEqual(self.request('/api/snapshot.json')[0], 503)
                status, health = self.request('/api/health')
                self.assertEqual((status, health['status']), (503, 'invalid-snapshot'))
                self.assertIsNone(health['generated_at'])

    def test_repaired_snapshot_serves_same_validated_timestamp(self):
        self.mission.write_text('not-json')
        self.assertEqual(self.request('/api/health')[0], 503)
        snap = {'generated_at': '2026-12-30T17:00:00Z', 'synthetic_count': 3}
        self.mission.write_text(json.dumps(snap), encoding='utf-8')
        self.assertEqual(self.request('/api/snapshot.json'), (200, snap))
        status, health = self.request('/api/health')
        self.assertEqual((status, health['status'], health['generated_at']),
                         (200, 'ok', snap['generated_at']))

    def test_state_endpoint_refuses_invalid_existing_data_not_empty(self):
        p = self.root / 'tasks.json'
        self.assertEqual(self.request('/api/tasks'), (200, {'items': [], 'note': 'state file not found'}))
        for raw in ('[1]', '{"tasks":', '{"tasks":{},"tasks":{}}', '{"tasks":{},"x":Infinity}'):
            with self.subTest(raw=raw):
                p.write_text(raw, encoding='utf-8')
                self.assertEqual(self.request('/api/tasks'), (500, {'error': 'invalid or unreadable state'}))
        p.write_text('{"tasks":{}}')
        self.assertEqual(self.request('/api/tasks'), (200, {'tasks': {}}))

    def test_present_invalid_primary_does_not_fall_back_to_old_state(self):
        (self.root / 'tasks.json').write_text('{"tasks":{"stale":{}}}')
        state = self.root / 'state'
        state.mkdir()
        (state / 'tasks.json').mkdir()
        self.assertEqual(self.request('/api/tasks'), (500, {'error': 'invalid or unreadable state'}))

    def test_actual_loopback_http_handler_rejects_invalid_then_recovers(self):
        server = HTTPServer(('127.0.0.1', 0), app.make_handler(str(self.root)))
        thread = threading.Thread(target=server.serve_forever, daemon=True)
        thread.start()
        conn = http.client.HTTPConnection('127.0.0.1', server.server_port, timeout=3)
        try:
            self.mission.write_text('[1]')
            conn.request('GET', '/api/health')
            response = conn.getresponse()
            self.assertEqual(response.status, 503)
            self.assertEqual(json.loads(response.read())['status'], 'invalid-snapshot')
            snap = {'generated_at': '2026-12-30T17:00:00Z', 'synthetic_count': 3}
            self.mission.write_text(json.dumps(snap))
            conn.request('GET', '/api/snapshot.json')
            response = conn.getresponse()
            self.assertEqual(response.status, 200)
            self.assertEqual(json.loads(response.read()), snap)
        finally:
            conn.close()
            server.shutdown()
            server.server_close()
            thread.join(timeout=3)

    def test_mutations_remain_refused(self):
        for method in ('POST', 'PUT', 'DELETE', 'PATCH'):
            status, _, body = app.route(method, '/api/snapshot.json', str(self.root))
            self.assertEqual(status, 405)
            self.assertTrue(json.loads(body)['readOnly'])
        self.assertFalse(self.mission.exists())
