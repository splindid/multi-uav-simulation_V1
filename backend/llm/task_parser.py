"""
LLM 任务解析模块 - 使用通义千问
"""
import json
import logging
import aiohttp
from typing import Dict, Any, Optional, Tuple, List
from config import Config

logger = logging.getLogger(__name__)

class TaskParser:
    def __init__(self):
        self.api_key = Config.QWEN_API_KEY
        self.model = Config.QWEN_MODEL
        
        self.system_prompt = """你是一个多无人车调度系统的任务解析器。
        
用户会用自然语言描述任务，你需要解析并输出结构化的任务指令。

支持的任务类型：
1. goto - 前往指定地点
2. surround - 包围目标
3. chase - 追击目标
4. search - 搜索区域
5. patrol - 巡逻路线

输出格式（JSON）：
{
    "success": true/false,
    "task_type": "goto|surround|chase|search|patrol",
    "targets": [[lng, lat], ...],  // 目标坐标列表
    "target_name": "地点名称",
    "vehicle_ids": [1, 2, 3],  // 指定车辆ID，空数组表示自动分配
    "vehicle_count": 3,  // 需要的车辆数量
    "strategy": "intercept|surround|direct",  // 策略
    "refresh_interval": 10,  // 刷新间隔（秒）
    "area": {"center": [lng, lat], "radius": 1000},  // 搜索区域
    "waypoints": [[lng, lat], ...],  // 巡逻路点
    "constraints": ["avoid_congestion", "fastest"],  // 约束条件
    "message": "解析说明"
}

常见地点坐标参考（北京）：
- 天安门: [116.397428, 39.90923]
- 故宫: [116.403414, 39.924091]
- 王府井: [116.417313, 39.914726]
- 西单: [116.373058, 39.913478]
- 国贸: [116.461174, 39.909652]
- 三里屯: [116.454173, 39.933468]

如果用户提到的地点不在列表中，请根据北京地理位置合理估算坐标。
如果用户说"我的位置"或"玩家位置"，返回 target_name 为 "player_position"。

请只返回JSON，不要有其他内容。"""

        self.predefined_locations = {
            "天安门": [116.397428, 39.90923],
            "故宫": [116.403414, 39.924091],
            "王府井": [116.417313, 39.914726],
            "西单": [116.373058, 39.913478],
            "国贸": [116.461174, 39.909652],
            "三里屯": [116.454173, 39.933468]
        }
        
    async def parse(self, user_input: str) -> Dict[str, Any]:
        """解析用户输入"""
        try:
            # 首先尝试使用 LLM
            result = await self._call_llm(user_input)
            if result:
                result = self._normalize_targets_in_task(result)
                result = await self._ensure_location_coordinates(result, user_input)
                return self._apply_routing_mode(result, user_input)
        except Exception as e:
            logger.warning(f"LLM 解析失败: {e}，使用规则解析")
            
        # 降级使用规则解析
        result = await self._rule_based_parse(user_input)
        result = self._normalize_targets_in_task(result)
        return self._apply_routing_mode(result, user_input)
        
    async def _call_llm(self, user_input: str) -> Optional[Dict[str, Any]]:
        """调用通义千问 API"""
        try:
            import dashscope
            from dashscope import Generation
            
            dashscope.api_key = self.api_key
            
            response = Generation.call(
                model=self.model,
                messages=[
                    {"role": "system", "content": self.system_prompt},
                    {"role": "user", "content": user_input}
                ],
                result_format='message'
            )
            
            if response.status_code == 200:
                content = response.output.choices[0].message.content
                # 提取 JSON
                return self._extract_json(content)
            else:
                logger.error(f"LLM API 错误: {response.message}")
                return None
                
        except ImportError:
            # 如果没有 dashscope，使用 HTTP 请求
            return await self._call_llm_http(user_input)
        except Exception as e:
            logger.error(f"LLM 调用错误: {e}")
            return None
            
    async def _call_llm_http(self, user_input: str) -> Optional[Dict[str, Any]]:
        """使用 HTTP 调用 LLM API"""
        url = "https://dashscope.aliyuncs.com/api/v1/services/aigc/text-generation/generation"
        
        headers = {
            "Authorization": f"Bearer {self.api_key}",
            "Content-Type": "application/json"
        }
        
        data = {
            "model": self.model,
            "input": {
                "messages": [
                    {"role": "system", "content": self.system_prompt},
                    {"role": "user", "content": user_input}
                ]
            }
        }
        
        try:
            async with aiohttp.ClientSession() as session:
                async with session.post(url, headers=headers, json=data) as resp:
                    if resp.status == 200:
                        result = await resp.json()
                        content = result["output"]["text"]
                        return self._extract_json(content)
                    else:
                        logger.error(f"HTTP API 错误: {resp.status}")
                        return None
        except Exception as e:
            logger.error(f"HTTP 请求错误: {e}")
            return None
            
    def _extract_json(self, content: str) -> Optional[Dict[str, Any]]:
        """从响应中提取 JSON"""
        try:
            # 尝试直接解析
            return json.loads(content)
        except json.JSONDecodeError:
            # 尝试提取 JSON 块
            import re
            json_match = re.search(r'\{[\s\S]*\}', content)
            if json_match:
                try:
                    return json.loads(json_match.group())
                except json.JSONDecodeError:
                    pass
        return None
        
    async def _rule_based_parse(self, user_input: str) -> Dict[str, Any]:
        """基于规则的解析（降级方案）"""
        user_input = user_input.lower()
        
        result = {
            "success": True,
            "task_type": "goto",
            "targets": [],
            "target_name": "",
            "vehicle_ids": [],
            "vehicle_count": 1,
            "strategy": "direct",
            "constraints": [],
            "message": "规则解析结果"
        }
        
        # 解析车辆数量
        import re
        count_match = re.search(r'(\d+)\s*辆', user_input)
        if count_match:
            result["vehicle_count"] = int(count_match.group(1))
            
        # 解析任务类型
        if any(word in user_input for word in ["包围", "围住", "包抄"]):
            result["task_type"] = "surround"
            result["strategy"] = "surround"
        elif any(word in user_input for word in ["追", "抓", "追击", "追捕"]):
            result["task_type"] = "chase"
            result["strategy"] = "intercept"
        elif any(word in user_input for word in ["搜索", "搜查", "寻找"]):
            result["task_type"] = "search"
        elif any(word in user_input for word in ["巡逻", "巡视"]):
            result["task_type"] = "patrol"
        else:
            result["task_type"] = "goto"
            
        # 解析地点
        locations = dict(self.predefined_locations)
        locations.update({
            "我": "player_position",
            "玩家": "player_position"
        })
        
        for name, coord in locations.items():
            if name in user_input:
                if coord == "player_position":
                    result["target_name"] = "player_position"
                else:
                    result["targets"].append(coord)
                    result["target_name"] = name
                break
        
        if not result["targets"] and result.get("target_name") not in ("", "player_position"):
            coord = await self._geocode_location(result["target_name"])
            if coord:
                result["targets"].append([coord[0], coord[1]])
        
        if not result["targets"]:
            inferred = self._extract_location_from_text(user_input)
            if inferred and inferred not in ("player_position", ""):
                coord = await self._geocode_location(inferred)
                if coord:
                    result["targets"].append([coord[0], coord[1]])
                    result["target_name"] = inferred
                
        # 解析约束
        if "避开拥堵" in user_input or "不堵" in user_input:
            result["constraints"].append("avoid_congestion")
        if "最快" in user_input or "快速" in user_input:
            result["constraints"].append("fastest")
            
        # 如果没有解析到目标，设置默认
        if not result["targets"] and result["target_name"] != "player_position":
            result["success"] = False
            result["message"] = "未能识别目标地点"
            
        routing_mode = self._infer_routing_mode(user_input)
        if routing_mode:
            result["routing_mode"] = routing_mode
        return result

    def _normalize_targets_in_task(self, task: Dict[str, Any]) -> Dict[str, Any]:
        targets = task.get("targets")
        task["targets"] = self._normalize_targets(targets)
        return task

    def _apply_routing_mode(self, task: Dict[str, Any], user_input: str) -> Dict[str, Any]:
        routing_mode = self._infer_routing_mode(user_input)
        if routing_mode and not task.get("routing_mode"):
            task["routing_mode"] = routing_mode
        return task
    
    def _normalize_targets(self, targets: Any) -> List[List[float]]:
        normalized: List[List[float]] = []
        if targets is None:
            return normalized
        if isinstance(targets, dict):
            return normalized
        if isinstance(targets, (list, tuple)):
            # 情况1：直接是 [lng, lat]
            if len(targets) == 2 and all(isinstance(val, (int, float)) for val in targets):
                return [[float(targets[0]), float(targets[1])]]
            # 情况2：列表中的每个元素才是坐标
            for item in targets:
                if isinstance(item, (list, tuple)) and len(item) >= 2:
                    try:
                        lng = float(item[0])
                        lat = float(item[1])
                        normalized.append([lng, lat])
                    except (TypeError, ValueError):
                        continue
        return normalized

    async def _ensure_location_coordinates(self, task: Dict[str, Any], user_input: str) -> Dict[str, Any]:
        targets = task.get("targets") or []
        location = task.get("target_name")
        if not location or location == "player_position":
            location = self._extract_location_from_text(user_input)
        if not location or location == "player_position":
            return task
        coord = await self._geocode_location(location)
        if not coord:
            return task
        lnglat = [coord[0], coord[1]]
        should_override = not targets
        if not should_override and len(targets) == 1 and location not in self.predefined_locations:
            should_override = True
        if should_override:
            task["targets"] = [lnglat]
            task["target_name"] = location
        return task
    
    def _extract_location_from_text(self, text: str) -> Optional[str]:
        import re
        pattern = re.search(r"(?:到|去|前往|驶向)([\u4e00-\u9fa5A-Za-z0-9\-·]+)", text)
        if pattern:
            return pattern.group(1)
        return None

    def _infer_routing_mode(self, text: str) -> Optional[str]:
        if not text:
            return None
        lowered = text.lower()
        prefer_gaode = [
            "真实道路", "真实路网", "沿着道路", "沿着公路",
            "走真实道路", "走高德", "高德路线", "高德道路",
            "real road", "real-road", "real roads", "drive on roads"
        ]
        for keyword in prefer_gaode:
            if keyword in text or keyword in lowered:
                return "gaode"
        prefer_internal = ["内部路线", "不用高德", "随便走", "别走真实", "自由导航", "internal route", "free route"]
        for keyword in prefer_internal:
            if keyword in text or keyword in lowered:
                return "internal"
        return None
    
    async def _geocode_location(self, location: Optional[str]) -> Optional[Tuple[float, float]]:
        if not location or not Config.AMAP_WEB_SERVICE_KEY:
            return None
        params = {
            "address": location,
            "key": Config.AMAP_WEB_SERVICE_KEY,
            "output": "json"
        }
        try:
            async with aiohttp.ClientSession() as session:
                async with session.get(Config.AMAP_GEOCODE_URL, params=params) as resp:
                    data = await resp.json(content_type=None)
        except Exception as exc:
            logger.warning("地理编码失败: %s", exc)
            return None
        if not data or data.get("status") != "1":
            return None
        geocodes = data.get("geocodes") or []
        if not geocodes:
            return None
        location_str = geocodes[0].get("location")
        if not location_str:
            return None
        try:
            lng_str, lat_str = location_str.split(",")
            return (float(lng_str), float(lat_str))
        except ValueError:
            return None