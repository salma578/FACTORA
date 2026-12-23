"""Small controlled local load tests for Phase 14."""

import statistics
import threading
import unittest

from flask import Flask
from backend.app import create_app


class Phase14LoadTests(unittest.TestCase):
    def test_repeated_classical_prediction_requests(self):
        app = create_app({"TESTING": True})
        client = app.test_client()
        durations = []
        statuses = []
        for _ in range(20):
            import time
            started = time.perf_counter()
            response = client.post(
                "/api/predict",
                json={
                    "headline": "City council approves public transport plan",
                    "article": "The council approved the plan after public review.",
                    "model": "logistic_regression",
                },
            )
            durations.append((time.perf_counter() - started) * 1000)
            statuses.append(response.status_code)
        self.assertEqual(set(statuses), {200})
        self.assertLess(statistics.median(durations), 5000)

    def test_limited_concurrent_classical_requests(self):
        app = create_app({"TESTING": True})
        statuses = []
        lock = threading.Lock()

        def request_once():
            response = app.test_client().post(
                "/api/predict",
                json={
                    "headline": "Public meeting approves transport plan",
                    "model": "logistic_regression",
                },
            )
            with lock:
                statuses.append(response.status_code)

        threads = [threading.Thread(target=request_once) for _ in range(4)]
        for thread in threads:
            thread.start()
        for thread in threads:
            thread.join(timeout=30)
        self.assertEqual(set(statuses), {200})

    def test_repeated_history_and_analytics_requests(self):
        app = create_app({"TESTING": True})
        client = app.test_client()
        history_statuses = [
            client.get("/api/history?page=1&page_size=20").status_code
            for _ in range(5)
        ]
        analytics_statuses = [
            client.get("/api/analytics/dashboard?range=30d").status_code
            for _ in range(5)
        ]
        self.assertTrue(all(status in {200, 503} for status in history_statuses))
        self.assertTrue(all(status in {200, 503} for status in analytics_statuses))
