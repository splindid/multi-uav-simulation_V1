"""Traffic module stub: real-time traffic disabled."""

from typing import Dict, List, Optional


class TrafficManager:
    """Minimal stub to keep previous interface intact when traffic is disabled."""

    async def fetch_traffic(self) -> Dict[str, object]:
        return {
            "roads": [],
            "evaluation": {
                "status": "disabled",
                "description": "交通态势功能已关闭"
            },
            "timestamp": ""
        }

    def get_road_weight(self, road_name: str) -> float:
        return 1.0

    async def geocode(self, address: str) -> Optional[List[float]]:
        return None

    async def get_route(self, origin: List[float], destination: List[float]) -> Optional[Dict]:
        return None