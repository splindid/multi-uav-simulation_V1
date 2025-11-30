"""高德路径规划客户端"""
import asyncio
import logging
from collections import OrderedDict
from typing import List, Tuple, Optional

import aiohttp
from aiohttp import ClientTimeout

from config import Config

logger = logging.getLogger(__name__)


class AMapRouteService:
    """调用高德 Web 服务获取真实道路路径"""

    def __init__(self):
        self.base_url = Config.AMAP_DIRECTION_URL
        self.api_key = Config.AMAP_WEB_SERVICE_KEY
        self.strategy = Config.AMAP_ROUTING_STRATEGY
        self.timeout = ClientTimeout(total=5)
        self.cache = OrderedDict()
        self.cache_ttl = 60  # seconds
        self.max_cache_size = 128
        self.last_request_ts = 0.0
        self.min_interval = 0.2  # 至多每0.2s调用一次，防止QPS超限

        if not self.api_key:
            logger.warning("AMapRouteService 初始化缺少 Web 服务 Key，实景路径将不可用")

    async def get_route(self, start: Tuple[float, float], goal: Tuple[float, float],
                        strategy: Optional[str] = None) -> Optional[List[Tuple[float, float]]]:
        """获取从 start 到 goal 的路径坐标"""
        if not self.api_key:
            return None

        cache_key = self._build_cache_key(start, goal, strategy or self.strategy)
        cached = self._get_from_cache(cache_key)
        if cached:
            return cached

        params = {
            "key": self.api_key,
            "origin": f"{start[0]},{start[1]}",
            "destination": f"{goal[0]},{goal[1]}",
            "strategy": strategy or self.strategy,
            "output": "json",
            "show_fields": "polyline",
            "extensions": "base"
        }

        try:
            await self._respect_rate_limit()
            async with aiohttp.ClientSession(timeout=self.timeout) as session:
                async with session.get(self.base_url, params=params) as resp:
                    data = await resp.json(content_type=None)
        except Exception as exc:
            logger.warning("调用高德驾车路径失败: %s", exc)
            return None

        if not data or data.get("status") != "1":
            logger.warning("高德驾车路径返回异常: status=%s info=%s", data.get("status"), data.get("info"))
            return None

        coordinates = self._parse_route(data)
        if coordinates:
            self._store_in_cache(cache_key, coordinates)
        return coordinates

    def _parse_route(self, data: dict) -> Optional[List[Tuple[float, float]]]:
        route = data.get("route", {})
        paths = route.get("paths") or []
        if not paths:
            return None

        steps = paths[0].get("steps") or []
        coordinates: List[Tuple[float, float]] = []

        for step in steps:
            polyline = step.get("polyline")
            if not polyline:
                continue
            for point in polyline.split(";"):
                try:
                    lng_str, lat_str = point.split(",")
                    lng = float(lng_str)
                    lat = float(lat_str)
                    if not coordinates or (coordinates[-1][0] != lng or coordinates[-1][1] != lat):
                        coordinates.append((lng, lat))
                except ValueError:
                    continue

        return coordinates if len(coordinates) >= 2 else None

    def _build_cache_key(self, start: Tuple[float, float], goal: Tuple[float, float], strategy: str) -> str:
        def quantize(val: float) -> float:
            return round(val, 4)
        return f"{quantize(start[0])},{quantize(start[1])}->{quantize(goal[0])},{quantize(goal[1])}|{strategy}"

    def _get_from_cache(self, key: str) -> Optional[List[Tuple[float, float]]]:
        if key in self.cache:
            entry = self.cache[key]
            if (asyncio.get_event_loop().time() - entry[0]) <= self.cache_ttl:
                self.cache.move_to_end(key)
                return entry[1]
            self.cache.pop(key, None)
        return None

    def _store_in_cache(self, key: str, value: List[Tuple[float, float]]):
        self.cache[key] = (asyncio.get_event_loop().time(), value)
        if len(self.cache) > self.max_cache_size:
            self.cache.popitem(last=False)

    async def _respect_rate_limit(self):
        now = asyncio.get_event_loop().time()
        elapsed = now - self.last_request_ts
        if elapsed < self.min_interval:
            await asyncio.sleep(self.min_interval - elapsed)
        self.last_request_ts = asyncio.get_event_loop().time()
