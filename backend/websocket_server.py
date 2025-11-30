"""
WebSocket 服务器
"""
import asyncio
import json
import logging
import math
import random
import websockets
from typing import Set, Dict, Any, List, Tuple, Optional
from datetime import datetime

from llm.task_parser import TaskParser
from planning.graph import DynamicGraph
from planning.orca import ORCASimulator
from planning.amap_distance import AMapDistanceService
from planning.amap_routes import AMapRouteService
from task.assignment import TaskAssignment
from task.adversarial import AdversarialStrategy
from vehicles.vehicle_manager import VehicleManager
from config import Config

logger = logging.getLogger(__name__)

class WebSocketServer:
    def __init__(self, host: str, port: int):
        self.host = host
        self.port = port
        self.clients: Set[websockets.WebSocketServerProtocol] = set()
        
        # 初始化各模块
        self.task_parser = TaskParser()
        self.graph = DynamicGraph()
        self.orca_simulator = ORCASimulator()
        self.task_assignment = TaskAssignment()
        self.adversarial = AdversarialStrategy()
        self.vehicle_manager = VehicleManager()
        self.distance_service: Optional[AMapDistanceService] = None
        self.route_service: Optional[AMapRouteService] = None
        self.default_route_mode = "gaode" if Config.ENABLE_AMAP_ROUTING else "internal"
        self.chase_refresh_interval = Config.CHASE_REFRESH_INTERVAL
        self._chase_loop_task = None
        self.current_spawn_center: List[float] = list(Config.MAP_CENTER)
        
        # 状态
        self.is_running = False
        self.player_position = None
        self.adversarial_mode = False
        
    async def start(self):
        """启动服务器"""
        self.is_running = True
        
        # 启动后台任务
        asyncio.create_task(self._global_replan_loop())
        asyncio.create_task(self._local_avoidance_loop())
        asyncio.create_task(self._vehicle_update_loop())
        self._chase_loop_task = asyncio.create_task(self._chase_refresh_loop())
        
        # 启动 WebSocket 服务器
        async with websockets.serve(self._handle_client, self.host, self.port):
            logger.info(f"WebSocket 服务器启动: ws://{self.host}:{self.port}")
            await asyncio.Future()  # 永久运行
            
    async def _handle_client(self, websocket: websockets.WebSocketServerProtocol):
        """处理客户端连接"""
        self.clients.add(websocket)
        client_id = id(websocket)
        logger.info(f"客户端连接: {client_id}")
        
        try:
            # 发送初始状态
            await self._send_initial_state(websocket)
            
            async for message in websocket:
                await self._process_message(websocket, message)
                
        except websockets.exceptions.ConnectionClosed:
            logger.info(f"客户端断开: {client_id}")
        finally:
            self.clients.discard(websocket)
            
    async def _send_initial_state(self, websocket):
        """发送初始状态"""
        state = {
            "type": "init",
            "data": {
                "vehicles": self.vehicle_manager.get_all_vehicles_state(),
                "mapCenter": Config.MAP_CENTER,
                "mapBounds": Config.MAP_BOUNDS,
                "routingMode": self.default_route_mode
            }
        }
        await websocket.send(json.dumps(state))
        
    async def _process_message(self, websocket, message: str):
        """处理消息"""
        try:
            data = json.loads(message)
            msg_type = data.get("type")
            
            if msg_type == "chat":
                await self._handle_chat(websocket, data.get("content", ""))
            elif msg_type == "add_vehicle":
                await self._handle_add_vehicle(data)
            elif msg_type == "remove_vehicle":
                await self._handle_remove_vehicle(data)
            elif msg_type == "player_position":
                await self._handle_player_position(data)
            elif msg_type == "set_mode":
                await self._handle_set_mode(data)
            elif msg_type == "manual_task":
                await self._handle_manual_task(data)
            elif msg_type == "routing_mode":
                await self._handle_routing_mode(data)
                
        except json.JSONDecodeError:
            logger.error(f"无效的 JSON: {message}")
        except Exception as e:
            logger.error(f"处理消息错误: {e}")
            await self._send_error(websocket, str(e))
            
    async def _handle_chat(self, websocket, content: str):
        """处理聊天/命令"""
        logger.info(f"收到命令: {content}")
        
        # 使用 LLM 解析任务
        task_result = await self.task_parser.parse(content)
        
        # 发送解析结果
        await self._broadcast({
            "type": "chat_response",
            "data": {
                "original": content,
                "parsed": task_result,
                "timestamp": datetime.now().isoformat()
            }
        })
        
        # 执行任务
        if task_result.get("success"):
            await self._execute_task(task_result)
            
    async def _execute_task(self, task_result: Dict[str, Any]):
        """执行解析后的任务"""
        task_type = task_result.get("task_type")
        
        if task_type == "goto":
            await self._execute_goto_task(task_result)
        elif task_type == "surround":
            await self._execute_surround_task(task_result)
        elif task_type == "chase":
            await self._execute_chase_task(task_result)
        elif task_type == "search":
            await self._execute_search_task(task_result)
        elif task_type == "patrol":
            await self._execute_patrol_task(task_result)
            
    async def _execute_goto_task(self, task: Dict):
        """执行前往任务"""
        targets = task.get("targets", [])
        vehicle_ids = await self._resolve_vehicle_ids(task, targets)
        
        if not vehicle_ids:
            logger.warning("没有可用车辆执行 goto 任务")
            return
        
        spawn_hint = self._get_primary_point(task)
        if spawn_hint:
            self._set_spawn_center(spawn_hint)
        expanded_targets = self._expand_targets(targets, len(vehicle_ids))
        if not expanded_targets:
            logger.warning("goto 任务缺少有效目标")
            return
        await self._broadcast_map_focus(expanded_targets[0])
        
        use_real_roads = self._task_requests_real_roads(task)
        distance_matrix = None
        if use_real_roads:
            distance_matrix = await self._get_distance_matrix(vehicle_ids, expanded_targets)
        assignments = self.task_assignment.assign(
            vehicle_ids,
            expanded_targets,
            self.vehicle_manager,
            distance_matrix=distance_matrix
        )
        
        if not assignments:
            logger.warning("goto 任务无法完成分配")
            return
        
        path_results = await self._plan_paths_for_assignments(assignments, use_amap=use_real_roads)
        for vid, meta in path_results.items():
            path = meta.get("path")
            if path:
                self.vehicle_manager.set_vehicle_path(vid, path, meta.get("route_mode", "internal"))
        
        await self._broadcast_paths(path_results)
        self.current_spawn_center = list(expanded_targets[0])
            
    async def _execute_surround_task(self, task: Dict):
        """执行包围任务"""
        target = task.get("target")
        if target:
            self._set_spawn_center(target)
        vehicle_ids = await self._resolve_vehicle_ids(task, [target] if target else None)
        
        if not vehicle_ids or not target:
            logger.warning("包围任务缺少车辆或目标")
            return
            
        # 计算包围点
        surround_positions = self.adversarial.calculate_surround_positions(
            target,
            len(vehicle_ids)
        )
        
        # 分配包围点
        use_real_roads = self._task_requests_real_roads(task)
        distance_matrix = None
        if use_real_roads:
            distance_matrix = await self._get_distance_matrix(vehicle_ids, surround_positions)
        assignments = self.task_assignment.assign(
            vehicle_ids,
            surround_positions,
            self.vehicle_manager,
            distance_matrix=distance_matrix
        )
        
        paths = await self._plan_paths_for_assignments(assignments, use_amap=use_real_roads)
        for vid, meta in paths.items():
            path = meta.get("path")
            if path:
                self.vehicle_manager.set_vehicle_path(vid, path, meta.get("route_mode", "internal"))
            
        await self._broadcast_paths(paths)
        
    async def _execute_chase_task(self, task: Dict):
        """执行追击任务"""
        self.adversarial_mode = True
        vehicle_ids = await self._resolve_vehicle_ids(task)
        refresh_interval = task.get("refresh_interval", Config.CHASE_REFRESH_INTERVAL)
        
        if not vehicle_ids:
            logger.warning("追击任务没有可用车辆")
            return
            
        self.adversarial.set_chase_mode(vehicle_ids, refresh_interval)
        self.chase_refresh_interval = refresh_interval
        await self._update_chase_strategy()
        
        await self._broadcast({
            "type": "mode_change",
            "data": {"mode": "chase", "vehicles": vehicle_ids}
        })
        
    async def _execute_search_task(self, task: Dict):
        """执行搜索任务"""
        area = task.get("area")
        area_center = area.get("center") if area else None
        if area_center:
            self._set_spawn_center(area_center)
        vehicle_ids = await self._resolve_vehicle_ids(task, [area_center] if area_center else None)
        
        if not vehicle_ids:
            logger.warning("搜索任务没有可用车辆")
            return
            
        # 生成搜索路径
        search_paths = self.adversarial.generate_search_pattern(
            area,
            len(vehicle_ids)
        )
        
        payload = {}
        for vid, path in zip(vehicle_ids, search_paths):
            if path:
                self.vehicle_manager.set_vehicle_path(vid, path, "internal")
                payload[vid] = {"path": path, "route_mode": "internal"}
            
        await self._broadcast_paths(payload)
        
    async def _execute_patrol_task(self, task: Dict):
        """执行巡逻任务"""
        waypoints = task.get("waypoints", [])
        preferred = [waypoints[0]] if waypoints else None
        vehicle_ids = await self._resolve_vehicle_ids(task, preferred)
        
        if not vehicle_ids:
            logger.warning("巡逻任务没有可用车辆")
            return
        
        for vid in vehicle_ids:
            self.vehicle_manager.set_patrol_route(vid, waypoints)
            
    async def _handle_add_vehicle(self, data: Dict):
        """添加车辆"""
        position = data.get("position")
        vehicle_id = self.vehicle_manager.add_vehicle(position)
        
        await self._broadcast_vehicle_added(vehicle_id)
        
    async def _handle_remove_vehicle(self, data: Dict):
        """移除车辆"""
        vehicle_id = data.get("vehicle_id")
        self.vehicle_manager.remove_vehicle(vehicle_id)
        
        await self._broadcast({
            "type": "vehicle_removed",
            "data": {"vehicle_id": vehicle_id}
        })
        
    async def _handle_player_position(self, data: Dict):
        """更新玩家位置"""
        self.player_position = data.get("position")
            
    async def _handle_set_mode(self, data: Dict):
        """设置模式"""
        mode = data.get("mode")
        self.adversarial_mode = mode == "adversarial"
        
        await self._broadcast({
            "type": "mode_change",
            "data": {"mode": mode}
        })
        
    async def _handle_manual_task(self, data: Dict):
        """处理手动任务"""
        vehicle_id = data.get("vehicle_id")
        target = data.get("target")
        
        start = self.vehicle_manager.get_vehicle_position(vehicle_id)
        use_amap = self._gaode_mode_enabled()
        path, route_mode = await self._plan_path(start, target, use_amap=use_amap)
        
        if path:
            self.vehicle_manager.set_vehicle_path(vehicle_id, path, route_mode)
            await self._broadcast_paths({vehicle_id: {"path": path, "route_mode": route_mode}})

    async def _handle_routing_mode(self, data: Dict[str, Any]):
        mode = (data.get("mode") or "").lower()
        if mode not in ("internal", "gaode"):
            return
        if mode == "gaode" and not Config.AMAP_WEB_SERVICE_KEY:
            await self._broadcast_system_message("未配置高德 Web 服务 Key，无法开启真实道路规划")
            await self._broadcast({
                "type": "routing_mode",
                "data": {"mode": self.default_route_mode}
            })
            return
        if mode == self.default_route_mode:
            return
        self.default_route_mode = mode
        logger.info("Routing mode switched to %s", mode)
        await self._broadcast({
            "type": "routing_mode",
            "data": {"mode": mode}
        })
    
    async def _broadcast_vehicle_added(self, vehicle_id: str):
        """通知前端新增车辆"""
        if not vehicle_id:
            return
        state = self.vehicle_manager.get_vehicle_state(vehicle_id)
        if state:
            await self._broadcast({
                "type": "vehicle_added",
                "data": state
            })
    
    async def _broadcast_system_message(self, message: str):
        if message:
            await self._broadcast({
                "type": "system_message",
                "data": {"message": message}
            })
    
    def _set_spawn_center(self, center: Optional[List[float]]):
        if not center or len(center) < 2:
            return
        try:
            lng = float(center[0])
            lat = float(center[1])
        except (TypeError, ValueError):
            return
        self.current_spawn_center = [lng, lat]

    def _get_primary_point(self, task: Dict[str, Any]) -> Optional[List[float]]:
        if not isinstance(task, dict):
            return None
        targets = task.get("targets") or []
        if targets:
            return targets[0]
        target = task.get("target")
        if target and len(target) >= 2:
            return target
        area = task.get("area") or {}
        center = area.get("center")
        if center and len(center) >= 2:
            return center
        return None

    async def _broadcast_map_focus(self, center: Optional[List[float]]):
        if center:
            self._set_spawn_center(center)
            await self._broadcast({
                "type": "map_focus",
                "data": {"center": center}
            })

    def _get_distance_service(self) -> Optional[AMapDistanceService]:
        if not Config.AMAP_WEB_SERVICE_KEY:
            return None
        if not self.distance_service:
            self.distance_service = AMapDistanceService()
        return self.distance_service

    def _get_route_service(self) -> Optional[AMapRouteService]:
        if not Config.AMAP_WEB_SERVICE_KEY:
            return None
        if not self.route_service:
            self.route_service = AMapRouteService()
        return self.route_service

    async def _get_distance_matrix(self, vehicle_ids: List[str], targets: List[List[float]]) -> Optional[List[List[float]]]:
        service = self._get_distance_service()
        if not service or not vehicle_ids or not targets:
            return None
        origins = [self.vehicle_manager.get_vehicle_position(vid) for vid in vehicle_ids]
        destinations = [tuple(target) for target in targets]
        return await service.get_distance_matrix(origins, destinations)

    def _task_requests_real_roads(self, task: Dict[str, Any]) -> bool:
        if not Config.AMAP_WEB_SERVICE_KEY:
            return False
        routing_mode = (task.get("routing_mode") or "").lower() if isinstance(task, dict) else ""
        if routing_mode == "gaode":
            return True
        if routing_mode == "internal":
            return False
        constraints = task.get("constraints") if isinstance(task, dict) else []
        normalized = {str(item).lower() for item in constraints or []}
        if normalized.intersection({"real_roads", "gaode_route", "amap_route", "真实道路"}):
            return True
        return self.default_route_mode == "gaode"

    def _gaode_mode_enabled(self) -> bool:
        return bool(Config.AMAP_WEB_SERVICE_KEY) and self.default_route_mode == "gaode"
    
    async def _spawn_vehicles(self, count: int, seed_position: Optional[List[float]] = None):
        """根据需要自动补充车辆"""
        spawned = 0
        while spawned < count:
            seed = seed_position or self.current_spawn_center
            position = None
            if seed:
                jitter_lng = seed[0] + random.uniform(-0.0005, 0.0005)
                jitter_lat = seed[1] + random.uniform(-0.0005, 0.0005)
                position = (jitter_lng, jitter_lat)
            vehicle_id = self.vehicle_manager.add_vehicle(position)
            if not vehicle_id:
                logger.warning("已达到最大车辆数量，无法继续添加")
                break
            spawned += 1
            await self._broadcast_vehicle_added(vehicle_id)
    
    async def _resolve_vehicle_ids(self, task: Dict, preferred_positions: Optional[List[List[float]]] = None) -> List[str]:
        """根据任务需求选择或创建车辆"""
        explicit_ids = task.get("vehicle_ids") or []
        if explicit_ids:
            return [vid for vid in explicit_ids if self.vehicle_manager.get_vehicle(vid)]
        
        requested_count = task.get("vehicle_count")
        if isinstance(requested_count, int) and requested_count > 0:
            available = self.vehicle_manager.get_available_vehicle_ids()
            if len(available) < requested_count:
                seed_candidates = preferred_positions or [self.current_spawn_center]
                seed = next((pos for pos in seed_candidates if pos), self.current_spawn_center)
                await self._spawn_vehicles(requested_count - len(available), seed)
                available = self.vehicle_manager.get_available_vehicle_ids()
            return available[:requested_count]
        
        available = self.vehicle_manager.get_available_vehicle_ids()
        if not available:
            seed_candidates = preferred_positions or [self.current_spawn_center]
            seed = next((pos for pos in seed_candidates if pos), self.current_spawn_center)
            await self._spawn_vehicles(1, seed)
            available = self.vehicle_manager.get_available_vehicle_ids()
        return available
    
    def _expand_targets(self, targets: List[List[float]], count: int) -> List[List[float]]:
        """扩展目标列表以匹配车辆数量"""
        if not targets or count <= 0:
            return []
        if len(targets) >= count:
            return targets[:count]
        if len(targets) == 1:
            return self._generate_radial_targets(targets[0], count)
        expanded = list(targets)
        duplicates_needed = count - len(targets)
        for i in range(duplicates_needed):
            base = targets[i % len(targets)]
            tier = i // len(targets) + 1
            angle = (2 * math.pi * (i + 1)) / count
            offset = 0.0001 * tier
            expanded.append([
                base[0] + offset * math.cos(angle),
                base[1] + offset * math.sin(angle)
            ])
        return expanded[:count]
    
    def _generate_radial_targets(self, center: List[float], count: int) -> List[List[float]]:
        """围绕目标生成均匀分布的点"""
        if count <= 1:
            return [center]
        points = [center]
        radius = 0.00025
        for i in range(1, count):
            angle = (2 * math.pi * (i - 1)) / max(1, count - 1)
            points.append([
                center[0] + radius * math.cos(angle),
                center[1] + radius * math.sin(angle)
            ])
        return points
    
    def _distance_meters(self, a: Tuple[float, float], b: Tuple[float, float]) -> float:
        if not a or not b:
            return float('inf')
        R = 6371000
        lat1 = math.radians(a[1])
        lat2 = math.radians(b[1])
        dlat = lat2 - lat1
        dlng = math.radians(b[0] - a[0])
        hav = math.sin(dlat / 2) ** 2 + math.cos(lat1) * math.cos(lat2) * math.sin(dlng / 2) ** 2
        return 2 * R * math.atan2(math.sqrt(hav), math.sqrt(1 - hav))
    
    async def _plan_paths_for_assignments(self, assignments: Dict[str, List[float]], use_amap: bool = False) -> Dict[str, Dict[str, Any]]:
        """根据车辆-目标分配生成路径"""
        results: Dict[str, Dict[str, Any]] = {}
        if not assignments:
            return results
        vehicle_ids = list(assignments.keys())
        for vid in vehicle_ids:
            start = self.vehicle_manager.get_vehicle_position(vid)
            goal = assignments[vid]
            path, route_mode = await self._plan_path(start, goal, use_amap=use_amap)
            if path:
                results[vid] = {"path": path, "route_mode": route_mode}
        return results
    
    async def _plan_path(self, start: Tuple[float, float], goal: Tuple[float, float], use_amap: bool = False) -> Tuple[List[Tuple[float, float]], str]:
        """路径规划：优先使用高德驾车路径，失败时退化为直线"""
        if not start or not goal:
            return [], "internal"

        start_pos = (float(start[0]), float(start[1]))
        goal_pos = (float(goal[0]), float(goal[1]))

        if use_amap:
            route = await self._get_amap_route(start_pos, goal_pos)
            if route:
                return route, "gaode"

        if start_pos == goal_pos:
            return [start_pos], "internal"
        return [start_pos, goal_pos], "internal"

    async def _get_amap_route(self, start: Tuple[float, float], goal: Tuple[float, float]) -> Optional[List[Tuple[float, float]]]:
        service = self._get_route_service()
        if not service:
            return None
        return await service.get_route(tuple(start), tuple(goal))

    async def _update_chase_strategy(self):
        """更新追击策略"""
        if not self.player_position:
            return
            
        chase_vehicles = self.adversarial.get_chase_vehicles()
        if not chase_vehicles:
            return
            
        # 计算拦截点
        intercept_points = self.adversarial.calculate_intercept_points(
            self.player_position,
            [self.vehicle_manager.get_vehicle_position(vid) for vid in chase_vehicles],
            len(chase_vehicles)
        )
        
        # 分配拦截点
        distance_matrix = None
        use_real_roads = self._gaode_mode_enabled()
        if use_real_roads:
            distance_matrix = await self._get_distance_matrix(chase_vehicles, intercept_points)
        assignments = self.task_assignment.assign(
            chase_vehicles,
            intercept_points,
            self.vehicle_manager,
            distance_matrix=distance_matrix
        )
        
        paths = {}
        arrived = []
        for vid, target in assignments.items():
            start = self.vehicle_manager.get_vehicle_position(vid)
            vehicle = self.vehicle_manager.get_vehicle(vid)
            use_amap = vehicle.route_mode == "gaode" if vehicle else use_real_roads
            path, route_mode = await self._plan_path(start, target, use_amap=use_amap)
            if not path:
                continue
            self.vehicle_manager.set_vehicle_path(vid, path, route_mode)
            paths[vid] = {"path": path, "route_mode": route_mode}
            if self.player_position and self._distance_meters(target, self.player_position) <= 30:
                arrived.append(vid)
        if paths:
            await self._broadcast_paths(paths)
        if arrived:
            await self._broadcast_system_message(
                f"车辆 {', '.join(a[:8] for a in arrived)} 已接近玩家位置，请下达新的指令"
            )
            
    async def _global_replan_loop(self):
        """全局重规划循环"""
        while self.is_running:
            try:
                # 获取所有有任务的车辆
                active_vehicles = self.vehicle_manager.get_active_vehicles()
                
                if active_vehicles:
                    # 重新规划路径
                    for vid in active_vehicles:
                        vehicle = self.vehicle_manager.get_vehicle(vid)
                        if vehicle.target:
                            start = vehicle.position
                            path, route_mode = await self._plan_path(
                                start,
                                vehicle.target,
                                use_amap=vehicle.route_mode == "gaode"
                            )
                            if path:
                                self.vehicle_manager.set_vehicle_path(vid, path, route_mode)
                            
            except Exception as e:
                logger.error(f"全局重规划错误: {e}")
                
            await asyncio.sleep(Config.GLOBAL_REPLAN_INTERVAL)
            
    async def _local_avoidance_loop(self):
        """局部避碰循环"""
        while self.is_running:
            try:
                vehicles = self.vehicle_manager.get_all_vehicles()
                
                if len(vehicles) > 1:
                    # ORCA 避碰计算
                    new_velocities = self.orca_simulator.compute_velocities(vehicles)
                    
                    for vid, velocity in new_velocities.items():
                        self.vehicle_manager.set_vehicle_velocity(vid, velocity)
                        
            except Exception as e:
                logger.error(f"局部避碰错误: {e}")
                
            await asyncio.sleep(Config.LOCAL_AVOIDANCE_INTERVAL)
            
    async def _vehicle_update_loop(self):
        """车辆位置更新循环"""
        while self.is_running:
            try:
                # 更新所有车辆位置
                self.vehicle_manager.update_positions(0.05)
                
                # 广播状态
                await self._broadcast({
                    "type": "vehicles_update",
                    "data": self.vehicle_manager.get_all_vehicles_state()
                })
                
            except Exception as e:
                logger.error(f"车辆更新错误: {e}")
                
            await asyncio.sleep(0.05)  # 20 FPS
    
    async def _chase_refresh_loop(self):
        """追击模式定期刷新"""
        while self.is_running:
            interval = max(0.5, float(self.chase_refresh_interval))
            await asyncio.sleep(interval)
            if not self.is_running:
                break
            if not self.adversarial_mode:
                continue
            try:
                await self._update_chase_strategy()
            except Exception as e:
                logger.error(f"追击刷新错误: {e}")
            
    async def _broadcast(self, message: Dict):
        """广播消息给所有客户端"""
        if self.clients:
            msg = json.dumps(message)
            await asyncio.gather(
                *[client.send(msg) for client in self.clients],
                return_exceptions=True
            )
            
    async def _broadcast_paths(self, paths: Dict[str, Any]):
        """广播路径更新"""
        if not paths:
            return
        payload = {}
        for vid, meta in paths.items():
            if not meta:
                continue
            if isinstance(meta, dict):
                raw_path = meta.get("path") or []
                route_mode = meta.get("route_mode") or "internal"
            else:
                raw_path = meta
                route_mode = "internal"
            if not raw_path:
                continue
            payload[vid] = {
                "path": [[point[0], point[1]] for point in raw_path],
                "route_mode": route_mode
            }
        if payload:
            await self._broadcast({
                "type": "paths_update",
                "data": payload
            })
        
    async def _send_error(self, websocket, error: str):
        """发送错误消息"""
        await websocket.send(json.dumps({
            "type": "error",
            "data": {"message": error}
        }))