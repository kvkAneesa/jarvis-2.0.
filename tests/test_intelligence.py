import asyncio
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
from backend.intelligence import listing, refresh
from backend import main
from backend.storage import SQLiteStore
import httpx

class IntelligenceTest(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory()
        self.store=SQLiteStore(Path(self.tmp.name)/'feeds.sqlite')
    def tearDown(self): self.tmp.cleanup()
    def test_initial_and_success_persistence(self):
        self.assertTrue(all(x['count'] is None for x in listing(self.store)))
        with patch('backend.intelligence.fetch_count',side_effect=[100,12]) as fetch:
            results=refresh(self.store)
            self.assertEqual([x['count'] for x in results],[100,12])
            self.assertTrue(all(x['status']=='ok' and x['last_success'] for x in results))
            self.assertEqual(listing(SQLiteStore(self.store.path)),results)
            refresh(self.store)
            self.assertEqual(fetch.call_count,2)
    def test_failure_retains_snapshot(self):
        self.store.write(lambda t:t.save_intelligence('cisa',{'count':42,'last_success':'2020-01-01T00:00:00+00:00','last_attempt':'2020-01-01T00:00:00+00:00','status':'ok'}))
        with patch('backend.intelligence.fetch_count',side_effect=httpx.ConnectError('test')):
            results=refresh(self.store)
        self.assertEqual(results[0]['count'],42)
        self.assertEqual(results[0]['status'],'unavailable')
        self.assertIsNone(results[1]['count'])

    def test_startup_sync_reports_result(self):
        with patch.object(main,'storage',return_value=self.store), patch('backend.intelligence.fetch_count',side_effect=[25,5]), self.assertLogs('uvicorn.error',level='INFO') as logs:
            asyncio.run(main.startup_feeds())
        self.assertIn('cisa=ok, nvd=ok',' '.join(logs.output))
        self.assertEqual([x['count'] for x in listing(self.store)],[25,5])
