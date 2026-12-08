"""Exercise the same HTML and JSON endpoints a judge uses."""
import contextlib
import json
import threading
import unittest
from urllib.error import HTTPError
from urllib.request import urlopen

from proofpath import App, ThreadingHTTPServer


class HTTPTests(unittest.TestCase):
    def test_judge_entrypoints(self):
        with ThreadingHTTPServer(('127.0.0.1', 0), App) as server:
            t = threading.Thread(target=server.serve_forever, daemon=True)
            t.start()
            base = f'http://127.0.0.1:{server.server_port}'
            try:
                with urlopen(base, timeout=3) as f:
                    self.assertIn('BLOCK · Expired delegation', f.read().decode())
                with urlopen(base + '/api/audit?ticket=DEMO-02', timeout=3) as f:
                    answer = json.load(f)
                self.assertEqual(answer['verdict'], 'ALLOW')
                self.assertEqual(answer['proof']['grant'], 'G-102')
                with self.assertRaises(HTTPError) as cm:
                    urlopen(base + '/api/audit?ticket=nonexistent', timeout=3)
                with contextlib.closing(cm.exception):
                    self.assertEqual(cm.exception.code, 404)
            finally:
                server.shutdown()
                t.join()


if __name__ == '__main__':
    unittest.main()
