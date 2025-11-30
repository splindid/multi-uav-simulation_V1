"""
D* Lite 动态路径规划算法
"""
import heapq
import logging
from typing import Dict, List, Tuple, Optional, Set
from .graph import DynamicGraph

logger = logging.getLogger(__name__)

class DStarLitePlanner:
    """D* Lite 路径规划器 - 支持动态环境"""
    
    def __init__(self):
        self.g: Dict[str, float] = {}
        self.rhs: Dict[str, float] = {}
        self.open_list: List = []
        self.km = 0
        self.start: str = ""
        self.goal: str = ""
        self.graph: Optional[DynamicGraph] = None
        self.last_start: str = ""
        
    def _calculate_key(self, node: str) -> Tuple[float, float]:
        """计算节点的优先级键值"""
        g_val = self.g.get(node, float('inf'))
        rhs_val = self.rhs.get(node, float('inf'))
        min_val = min(g_val, rhs_val)
        
        h = self.graph.heuristic(self.start, node) if self.graph else 0
        
        return (min_val + h + self.km, min_val)
        
    def _update_vertex(self, node: str):
        """更新节点"""
        if node != self.goal:
            # rhs(s) = min(c(s,s') + g(s')) for all successors
            min_rhs = float('inf')
            for neighbor, weight in self.graph.get_neighbors(node):
                cost = weight + self.g.get(neighbor, float('inf'))
                min_rhs = min(min_rhs, cost)
            self.rhs[node] = min_rhs
            
        # 从开放列表中移除（如果存在）
        self.open_list = [item for item in self.open_list if item[2] != node]
        heapq.heapify(self.open_list)
        
        # 如果不一致，加入开放列表
        if self.g.get(node, float('inf')) != self.rhs.get(node, float('inf')):
            key = self._calculate_key(node)
            heapq.heappush(self.open_list, (key[0], key[1], node))
            
    def _compute_shortest_path(self):
        """计算最短路径"""
        iterations = 0
        max_iterations = 50000
        
        while self.open_list and iterations < max_iterations:
            iterations += 1
            
            start_key = self._calculate_key(self.start)
            
            if self.open_list[0][0] >= start_key[0] and \
               self.rhs.get(self.start, float('inf')) == self.g.get(self.start, float('inf')):
                break
                
            k_old = self.open_list[0][:2]
            _, _, u = heapq.heappop(self.open_list)
            
            k_new = self._calculate_key(u)
            
            if k_old < k_new:
                heapq.heappush(self.open_list, (k_new[0], k_new[1], u))
            elif self.g.get(u, float('inf')) > self.rhs.get(u, float('inf')):
                self.g[u] = self.rhs[u]
                # 更新前驱节点
                for neighbor, _ in self.graph.get_neighbors(u):
                    self._update_vertex(neighbor)
            else:
                self.g[u] = float('inf')
                self._update_vertex(u)
                for neighbor, _ in self.graph.get_neighbors(u):
                    self._update_vertex(neighbor)
                    
    async def plan(self, graph: DynamicGraph,
                   start: Tuple[float, float],
                   goal: Tuple[float, float]) -> List[Tuple[float, float]]:
        """规划路径"""
        self.graph = graph
        self.start = graph.get_nearest_node(start)
        self.goal = graph.get_nearest_node(goal)
        
        if not self.start or not self.goal:
            return [start, goal]
            
        # 初始化
        self._initialize()
        
        # 计算最短路径
        self._compute_shortest_path()
        
        # 提取路径
        path_nodes = self._extract_path()
        
        if not path_nodes:
            return [start, goal]
            
        path = graph.path_to_coordinates(path_nodes)
        if path:
            path[0] = start
            path[-1] = goal
            
        return path
        
    def _initialize(self):
        """初始化 D* Lite"""
        self.g = {}
        self.rhs = {}
        self.open_list = []
        self.km = 0
        
        self.rhs[self.goal] = 0
        
        key = self._calculate_key(self.goal)
        heapq.heappush(self.open_list, (key[0], key[1], self.goal))
        
    def _extract_path(self) -> List[str]:
        """提取路径"""
        if self.g.get(self.start, float('inf')) == float('inf'):
            return []
            
        path = [self.start]
        current = self.start
        
        max_steps = 10000
        steps = 0
        
        while current != self.goal and steps < max_steps:
            steps += 1
            
            best_neighbor = None
            best_cost = float('inf')
            
            for neighbor, weight in self.graph.get_neighbors(current):
                cost = weight + self.g.get(neighbor, float('inf'))
                if cost < best_cost:
                    best_cost = cost
                    best_neighbor = neighbor
                    
            if best_neighbor is None:
                break
                
            current = best_neighbor
            path.append(current)
            
        return path
        
    async def replan(self, new_start: Tuple[float, float],
                    changed_edges: List[Tuple[str, str]]) -> List[Tuple[float, float]]:
        """重规划（当环境变化时）"""
        old_start = self.start
        self.start = self.graph.get_nearest_node(new_start)
        
        # 更新 km
        self.km += self.graph.heuristic(old_start, self.start)
        self.last_start = old_start
        
        # 更新变化的边
        for from_node, to_node in changed_edges:
            self._update_vertex(from_node)
            
        # 重新计算
        self._compute_shortest_path()
        
        # 提取新路径
        path_nodes = self._extract_path()
        
        if not path_nodes:
            return [new_start, self.graph.get_node_position(self.goal)]
            
        path = self.graph.path_to_coordinates(path_nodes)
        path[0] = new_start
        
        return path