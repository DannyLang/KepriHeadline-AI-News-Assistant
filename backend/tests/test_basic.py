import time
import pytest
from unittest.mock import patch
import os
import sys

# Ensure project root is on sys.path for imports when running from different roots
sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), '..')))

from scraper import SafeHttpClient, ContentExtractor


def test_rate_limiting():
    client = SafeHttpClient(min_delay_seconds=2, default_timeout=5)
    start = time.time()

    with patch('requests.Session.get') as mock_get:
        mock_get.return_value.status_code = 200
        mock_get.return_value.text = ''
        client.get("http://example.com/1")
        client.get("http://example.com/2")

    elapsed = time.time() - start
    assert elapsed >= 2


def test_article_extraction():
    html = "<h2>Test Title</h2><p>Test content paragraph with enough length to pass.</p>"
    extractor = ContentExtractor()

    with patch('requests.get') as mock_get:
        mock_get.return_value.status_code = 200
        mock_get.return_value.text = html
        # Directly test extractor using BeautifulSoup, since ContentExtractor extracts from soup
        from bs4 import BeautifulSoup
        soup = BeautifulSoup(html, 'html.parser')
        data = extractor.extract_from_soup(soup)

    assert data.get('title') == "Test Title"
    assert len(data.get('content', '')) > 0

