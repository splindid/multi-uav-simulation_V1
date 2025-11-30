"""
动态图结构 - 用于路径规划
"""
import math
import logging
from typing import Dict, List, Tuple, Optional, Set
from dataclasses import dataclass
import numpy as np
from config import Config

logger = logging.getLogger(__name__)

@dataclass
class Node:
    """图节点"""
    id: str
    lng: float
    lat: float
    neighbors: List[str] = None
    
    def __post_init__(self):
        if self.neighbors is None:
            self.neighbors = []
            
    @property
    def position(self) -> Tuple[float, float]:
        return (self.lng, self.lat)

@dataclass
class Edge:
    """图边"""
    id: str
    start_node: str
    end_node: str
    distance: float
    base_weight: float
    current_weight: float
    congestion_level: int = 1
    speed: float = 60.0
    
class DynamicGraph:
    """动态路网图"""
    
    def __init__(self):
        self.nodes: Dict[str, Node] = {}
        self.edges: Dict[str, Edge] = {}
        self.adjacency: Dict[str, Dict[str, str]] = {}  # node_id -> {neighbor_id: edge_id}
        self.grid_size = 0.001  # 网格大小（约100米）
        self._build_grid_graph()
        
    def _build_grid_graph(self):
        """构建网格图"""
        bounds = Config.MAP_BOUNDS
        
        lng_steps = int((bounds['max_lng'] - bounds['min_lng']) / self.grid_size)
        lat_steps = int((bounds['max_lat'] - bounds['min_lat']) / self.grid_size)
        
        # 创建节点
        for i in range(lng_steps + 1):
            for j in range(lat_steps + 1):
                lng = bounds['min_lng'] + i * self.grid_size
                lat = bounds['min_lat'] + j * self.grid_size
                node_id = f"n_{i}_{j}"
                
                self.nodes[node_id] = Node(
                    id=node_id,
                    lng=lng,
                    lat=lat
                )
                self.adjacency[node_id] = {}
                
        # 创建边（8向连接）
        directions = [
            (0, 1), (1, 0), (0, -1), (-1, 0),  # 上下左右
            (1, 1), (1, -1), (-1, 1), (-1, -1)  # 对角线
        ]
        
        for i in range(lng_steps + 1):
            for j in range(lat_steps + 1):
                node_id = f"n_{i}_{j}"
                node = self.nodes[node_id]
                
                for di, dj in directions:
                    ni, nj = i + di, j + dj
                    if 0 <= ni <= lng_steps and 0 <= nj <= lat_steps:
                        neighbor_id = f"n_{ni}_{nj}"
                        neighbor = self.nodes[neighbor_id]
                        
                        # 计算距离
                        distance = self._haversine_distance(
                            node.lng, node.lat,
                            neighbor.lng, neighbor.lat
                        )
                        
                        edge_id = f"e_{node_id}_{neighbor_id}"
                        
                        self.edges[edge_id] = Edge(
                            id=edge_id,
                            start_node=node_id,
                            end_node=neighbor_id,
                            distance=distance,
                            base_weight=distance,
                            current_weight=distance
                        )
                        
                        self.adjacency[node_id][neighbor_id] = edge_id
                        node.neighbors.append(neighbor_id)
                        
        logger.info(f"构建图完成: {len(self.nodes)} 节点, {len(self.edges)} 边")
        
    def _haversine_distance(self, lng1: float, lat1: float, 
                           lng2: float, lat2: float) -> float:
        """计算两点之间的距离（米）"""
        R = 6371000  # 地球半径（米）
        
        lat1_rad = math.radians(lat1)
        lat2_rad = math.radians(lat2)
        delta_lat = math.radians(lat2 - lat1)
        delta_lng = math.radians(lng2 - lng1)
        
        a = (math.sin(delta_lat / 2) ** 2 + 
             math.cos(lat1_rad) * math.cos(lat2_rad) * 
             math.sin(delta_lng / 2) ** 2)
        c = 2 * math.atan2(math.sqrt(a), math.sqrt(1 - a))
        
        return R * c
        
    def update_weights(self, traffic_data: Dict):
        """根据交通数据更新边权重"""
        roads = traffic_data.get("roads", [])
        
        for road in roads:
            polyline = road.get("polyline", [])
            congestion_factor = road.get("congestion_factor", 1.0)
            speed = road.get("speed", 60)
            status = road.get("status", 1)
            
            # 找到受影响的边
            for point in polyline:
                near_node = self._find_nearest_node(point[0], point[1])
                if near_node:
                    # 更新该节点所有出边的权重
                    for neighbor_id, edge_id in self.adjacency.get(near_node, {}).items():
                        edge = self.edges[edge_id]
                        edge.congestion_level = status
                        edge.speed = speed
                        edge.current_weight = edge.base_weight * congestion_factor
                        
        logger.debug(f"更新了 {len(roads)} 条道路的权重")
        
    def _find_nearest_node(self, lng: float, lat: float) -> Optional[str]:
        """找到最近的节点"""
        bounds = Config.MAP_BOUNDS
        
        if not (bounds['min_lng'] <= lng <= bounds['max_lng'] and
                bounds['min_lat'] <= lat <= bounds['max_lat']):
            return None
            
        i = int((lng - bounds['min_lng']) / self.grid_size)
        j = int((lat - bounds['min_lat']) / self.grid_size)
        
        node_id = f"n_{i}_{j}"
        if node_id in self.nodes:
            return node_id
        return None
        
    def get_nearest_node(self, position: Tuple[float, float]) -> str:
        """获取最近的节点ID"""
        node_id = self._find_nearest_node(position[0], position[1])
        
        if node_id:
            return node_id
            
        # 如果不在范围内，找最近的
        min_dist = float('inf')
        nearest = None
        
        for nid, node in self.nodes.items():
            dist = self._haversine_distance(
                position[0], position[1],
                node.lng, node.lat
            )
            if dist < min_dist:
                min_dist = dist
                nearest = nid
                
        return nearest
        
    def get_node_position(self, node_id: str) -> Tuple[float, float]:
        """获取节点坐标"""
        node = self.nodes.get(node_id)
        if node:
            return node.position
        return (0, 0)
        
    def get_neighbors(self, node_id: str) -> List[Tuple[str, float]]:
        """获取邻居节点和边权重"""
        neighbors = []
        for neighbor_id, edge_id in self.adjacency.get(node_id, {}).items():
            edge = self.edges[edge_id]
            neighbors.append((neighbor_id, edge.current_weight))
        return neighbors
        
    def get_edge_weight(self, from_node: str, to_node: str) -> float:
        """获取边权重"""
        edge_id = self.adjacency.get(from_node, {}).get(to_node)
        if edge_id:
            return self.edges[edge_id].current_weight
        return float('inf')
        
    def heuristic(self, node1: str, node2: str) -> float:
        """启发式函数（欧几里得距离）"""
        pos1 = self.get_node_position(node1)
        pos2 = self.get_node_position(node2)
        return self._haversine_distance(pos1[0], pos1[1], pos2[0], pos2[1])
        
    def path_to_coordinates(self, path: List[str]) -> List[Tuple[float, float]]:
        """将路径节点转换为坐标"""
        return [self.get_node_position(node_id) for node_id in path]