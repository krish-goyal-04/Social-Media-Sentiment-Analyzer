"""Run from Backend with python -m unittest test_search_shutdown."""
import sys
import unittest
from unittest.mock import AsyncMock, MagicMock, patch

import aiohttp
from fastapi import HTTPException


# Avoid loading .env, trained models or data files.
with patch.dict(sys.modules, {name: MagicMock() for name in (
    "Keyword_Extractor", "Sentiment_Analysis", "Emotion_Detection",
    "Text_Preprocessing", "pandas", "dotenv",
)}):
    import Main


def response(status, data):
    context = MagicMock()
    context.__aenter__.return_value.status = status
    context.__aenter__.return_value.json = AsyncMock(return_value=data)
    return context


class SearchTests(unittest.IsolatedAsyncioTestCase):
    async def analyze(self, *pages):
        with patch.object(aiohttp.ClientSession, "get", side_effect=pages) as get:
            with patch("asyncio.sleep", new_callable=AsyncMock):
                try:
                    return await Main.mainFun(Main.QueryRequest(query="example"))
                finally:
                    self.assertEqual(get.call_count, len(pages))

    async def test_discontinued_search_is_not_a_successful_empty_analysis(self):
        with self.assertRaises(HTTPException) as error:
            await self.analyze(response(410, {"code": "service_discontinued"}))
        self.assertEqual(error.exception.status_code, 502)

    async def test_discontinued_second_page_discards_partial_analysis(self):
        first = {"tweets": [{"id": "1", "text": "a" * 40}], "next_cursor": "next"}
        with self.assertRaises(HTTPException) as error:
            await self.analyze(response(200, first), response(410, {"code": "service_discontinued"}))
        self.assertEqual(error.exception.status_code, 502)

    async def test_valid_empty_search_remains_successful(self):
        result = await self.analyze(response(200, {"tweets": []}))
        self.assertEqual(result, {"tweetsData": [], "keywords": []})

    async def test_rate_limit_still_retries(self):
        result = await self.analyze(response(429, {}), response(200, {"tweets": []}))
        self.assertEqual(result, {"tweetsData": [], "keywords": []})
