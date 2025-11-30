"""高德驾车距离矩阵服务"""
import asyncio
import logging
from collections import OrderedDict
from typing import List, Tuple, Optional

import aiohttp
from aiohttp import ClientTimeout

from config import Config

logger = logging.getLogger(__name__)


class AMapDistanceService:
    """调用高德距离矩阵 API，用于获取道路距离/时间"""

    def __init__(self):
        self.api_key = Config.AMAP_WEB_SERVICE_KEY
        self.base_url = Config.AMAP_DISTANCE_URL
        self.timeout = ClientTimeout(total=5)
        self.cache: OrderedDict[str, Tuple[float, dict]] = OrderedDict()
        self.cache_ttl = 60  # seconds
        self.max_cache_size = 128
        self.last_request_ts = 0.0
        self.min_interval = 0.2  # 控制 QPS

        if not self.api_key:
            logger.warning("AMapDistanceService 缺少 Web 服务 Key，将无法使用真实道路距离")

    async def get_distance_matrix(
        self,
        origins: List[Tuple[float, float]],
        destinations: List[Tuple[float, float]]
    ) -> Optional[List[List[float]]]:
        """获取 origins -> destinations 的驾车距离矩阵（单位米）"""
        if not self.api_key or not origins or not destinations:
            return None

        cache_key = self._build_cache_key(origins, destinations)
        cached = self._get_from_cache(cache_key)
        if cached:
            return cached

        origin_str = ";".join(f"{lng},{lat}" for lng, lat in origins)
        dest_str = ";".join(f"{lng},{lat}" for lng, lat in destinations)

        params = {
            "origins": origin_str,
            "destination": dest_str,
            "type": "1",  # 驾车
            "key": self.api_key
        }

        try:
            await self._respect_rate_limit()
            async with aiohttp.ClientSession(timeout=self.timeout) as session:
                async with session.get(self.base_url, params=params) as resp:
                    data = await resp.json(content_type=None)
        except Exception as exc:
            logger.warning("调用高德距离矩阵失败: %s", exc)
            return None

        if not data or data.get("status") != "1":
            logger.warning("距离矩阵返回异常: status=%s info=%s", data.get("status"), data.get("info"))
            return None

        results = data.get("results") or []
        matrix = self._parse_matrix(results, len(origins), len(destinations))
        if matrix:
            self._store_in_cache(cache_key, matrix)
        return matrix

    def _parse_matrix(self, results: List[dict], n_origins: int, n_destinations: int) -> Optional[List[List[float]]]:
        matrix = [[float("inf")] * n_destinations for _ in range(n_origins)]
        for item in results:
            try:
                row = int(item.get("origin_id", 0)) - 1
                col = int(item.get("destination_id", 0)) - 1
                distance = float(item.get("distance", float("inf")))
            except (TypeError, ValueError):
                continue
            if 0 <= row < n_origins and 0 <= col < n_destinations:
                matrix[row][col] = distance
        return matrix

    def _build_cache_key(self, origins, destinations) -> str:
        def quantize(pt: Tuple[float, float]) -> str:
            return f"{round(pt[0], 4)},{round(pt[1], 4)}"

        origin_key = ";".join(quantize(pt) for pt in origins)
        dest_key = ";".join(quantize(pt) for pt in destinations)
        return f"{origin_key}|{dest_key}"

    def _get_from_cache(self, key: str) -> Optional[List[List[float]]]:
        if key in self.cache:
            ts, value = self.cache[key]
            if (asyncio.get_event_loop().time() - ts) <= self.cache_ttl:
                self.cache.move_to_end(key)
                return value
            self.cache.pop(key, None)
        return None

    def _store_in_cache(self, key: str, value: List[List[float]]):
        self.cache[key] = (asyncio.get_event_loop().time(), value)
        if len(self.cache) > self.max_cache_size:
            self.cache.popitem(last=False)

    async def _respect_rate_limit(self):
        now = asyncio.get_event_loop().time()
        elapsed = now - self.last_request_ts
        if elapsed < self.min_interval:
            await asyncio.sleep(self.min_interval - elapsed)
        self.last_request_ts = asyncio.get_event_loop().time()