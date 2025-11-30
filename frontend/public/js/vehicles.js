/**
 * 车辆管理模块
 */
class VehicleManager {
    constructor() {
        this.vehicles = new Map();
        this.selectedVehicleId = null;
    }
    
    // 更新所有车辆
    updateVehicles(vehiclesData) {
        const currentIds = new Set(vehiclesData.map(v => v.id));
        
        // 移除不存在的车辆
        this.vehicles.forEach((vehicle, id) => {
            if (!currentIds.has(id)) {
                this.removeVehicle(id);
            }
        });
        
        // 更新或添加车辆
        vehiclesData.forEach(vehicleData => {
            this.updateVehicle(vehicleData);
        });
        
        // 更新 UI
        this._updateVehicleList();
        this._updateVehicleCount();
        this._refreshSelectedVehicleInfo();
    }
    
    // 更新单个车辆
    updateVehicle(vehicleData) {
        if (!vehicleData.route_mode) {
            vehicleData.route_mode = 'internal';
        }
        const existing = this.vehicles.get(vehicleData.id);
        let updated;
        if (existing) {
            Object.assign(existing, vehicleData);
            updated = existing;
        } else {
            this.vehicles.set(vehicleData.id, vehicleData);
            updated = vehicleData;
        }
        
        window.mapManager.updateVehicleMarker(updated);
    }
    
    // 添加车辆
    addVehicle(vehicleData) {
        if (!vehicleData.route_mode) {
            vehicleData.route_mode = 'internal';
        }
        this.vehicles.set(vehicleData.id, vehicleData);
        window.mapManager.addVehicleMarker(vehicleData);
        this._updateVehicleList();
        this._updateVehicleCount();
    }
    
    // 移除车辆
    removeVehicle(vehicleId) {
        this.vehicles.delete(vehicleId);
        window.mapManager.removeVehicleMarker(vehicleId);
        
        if (this.selectedVehicleId === vehicleId) {
            this.selectedVehicleId = null;
            this._hideVehicleInfo();
        }
        
        this._updateVehicleList();
        this._updateVehicleCount();
    }
    
    // 选择车辆
    selectVehicle(vehicleId) {
        this.selectedVehicleId = vehicleId;
        const vehicle = this.vehicles.get(vehicleId);
        
        if (vehicle) {
            this._showVehicleInfo(vehicle);
            this._highlightVehicleInList(vehicleId);
            
            // 将地图中心移到车辆位置
            window.mapManager.setCenter(vehicle.position);
        }
    }
    
    // 获取车辆
    getVehicle(vehicleId) {
        return this.vehicles.get(vehicleId);
    }
    
    // 获取所有车辆
    getAllVehicles() {
        return Array.from(this.vehicles.values());
    }
    
    // 获取车辆数量
    getVehicleCount() {
        return this.vehicles.size;
    }
    
    // 清除所有车辆
    clearAll() {
        this.vehicles.forEach((_, id) => {
            window.mapManager.removeVehicleMarker(id);
        });
        this.vehicles.clear();
        this.selectedVehicleId = null;
        this._updateVehicleList();
        this._updateVehicleCount();
        this._hideVehicleInfo();
    }
    
    // 更新路径
    updatePaths(pathsData) {
        Object.entries(pathsData).forEach(([vehicleId, path]) => {
            let routeMode;
            let points = path;
            if (path && !Array.isArray(path)) {
                points = path.path || [];
                routeMode = path.route_mode;
            }
            window.mapManager.updateVehiclePath(vehicleId, points);
            
            // 更新车辆目标
            const vehicle = this.vehicles.get(vehicleId);
            const pathArray = points || [];
            if (vehicle && pathArray.length > 0) {
                vehicle.path = pathArray;
                vehicle.path_index = 0;
                vehicle.target = pathArray[pathArray.length - 1];
                if (routeMode) {
                    vehicle.route_mode = routeMode;
                }
            }
        });
    }
    
    // 更新车辆列表 UI
    _updateVehicleList() {
        const listContainer = document.getElementById('vehicle-list');
        if (!listContainer) return;
        
        listContainer.innerHTML = '';
        
        this.vehicles.forEach((vehicle, id) => {
            const item = this._createVehicleListItem(vehicle);
            listContainer.appendChild(item);
        });
    }
    
    // 创建车辆列表项
    _createVehicleListItem(vehicle) {
        const item = document.createElement('div');
        item.className = 'vehicle-item';
        item.dataset.id = vehicle.id;
        
        if (vehicle.id === this.selectedVehicleId) {
            item.classList.add('selected');
        }
        
        const statusText = {
            'idle': '空闲',
            'moving': '移动中',
            'arrived': '已到达'
        };
        
        item.innerHTML = `
            <div class="vehicle-info">
                <span class="vehicle-icon">🚗</span>
                <div class="vehicle-details">
                    <div class="vehicle-id">${vehicle.id.substring(0, 8)}</div>
                    <div class="vehicle-status ${vehicle.status}">${statusText[vehicle.status] || vehicle.status}</div>
                </div>
            </div>
            <div class="vehicle-actions">
                <button class="action-btn locate" title="定位">📍</button>
                <button class="action-btn delete" title="删除">🗑️</button>
            </div>
        `;
        
        // 点击选择
        item.addEventListener('click', (e) => {
            if (!e.target.classList.contains('action-btn')) {
                this.selectVehicle(vehicle.id);
            }
        });
        
        // 定位按钮
        item.querySelector('.locate').addEventListener('click', (e) => {
            e.stopPropagation();
            window.mapManager.setCenter(vehicle.position);
            window.mapManager.map.setZoom(16);
        });
        
        // 删除按钮
        item.querySelector('.delete').addEventListener('click', (e) => {
            e.stopPropagation();
            if (confirm(`确定删除车辆 ${vehicle.id.substring(0, 8)}？`)) {
                window.wsClient.sendRemoveVehicle(vehicle.id);
            }
        });
        
        return item;
    }
    
    // 更新车辆数量显示
    _updateVehicleCount() {
        const countEl = document.getElementById('vehicle-count');
        if (countEl) {
            countEl.textContent = `${this.vehicles.size} 辆`;
        }
    }
    
    // 高亮列表中的车辆
    _highlightVehicleInList(vehicleId) {
        const items = document.querySelectorAll('.vehicle-item');
        items.forEach(item => {
            item.classList.toggle('selected', item.dataset.id === vehicleId);
        });
    }
    
    // 显示车辆信息面板
    _showVehicleInfo(vehicle) {
        const panel = document.getElementById('vehicle-info-panel');
        const content = document.getElementById('vehicle-info-content');
        
        if (!panel || !content) return;
        
        const speedMs = typeof vehicle.speed === 'number' ? vehicle.speed : 0;
        const speedKmh = (speedMs * 3.6).toFixed(1);
        const [lng, lat] = vehicle.position;
        const remaining = this._calculateRemainingDistance(vehicle);
        const remainingText = remaining > 1000
            ? `${(remaining / 1000).toFixed(2)} km`
            : `${remaining.toFixed(0)} m`;
        const routeLabel = this._describeRouteMode(vehicle.route_mode);
        const pathNodes = vehicle.path ? vehicle.path.length : 0;
        
        content.innerHTML = `
            <div class="info-row">
                <span class="info-label">ID:</span>
                <span class="info-value">${vehicle.id}</span>
            </div>
            <div class="info-row">
                <span class="info-label">状态:</span>
                <span class="info-value status-${vehicle.status}">${vehicle.status}</span>
            </div>
            <div class="info-row">
                <span class="info-label">位置:</span>
                <span class="info-value">${lng.toFixed(6)}, ${lat.toFixed(6)}</span>
            </div>
            <div class="info-row">
                <span class="info-label">速度:</span>
                <span class="info-value">${speedKmh} km/h</span>
            </div>
            <div class="info-row">
                <span class="info-label">朝向:</span>
                <span class="info-value">${(vehicle.heading || 0).toFixed(1)}°</span>
            </div>
            <div class="info-row">
                <span class="info-label">线路:</span>
                <span class="info-value">${routeLabel}</span>
            </div>
            ${vehicle.target ? `
            <div class="info-row">
                <span class="info-label">目标:</span>
                <span class="info-value">${vehicle.target[0].toFixed(6)}, ${vehicle.target[1].toFixed(6)}</span>
            </div>
            ` : ''}
            <div class="info-row">
                <span class="info-label">剩余航程:</span>
                <span class="info-value">${remaining > 0 ? remainingText : '—'}</span>
            </div>
            <div class="info-row">
                <span class="info-label">路径节点:</span>
                <span class="info-value">${pathNodes}</span>
            </div>
        `;
        
        panel.classList.remove('hidden');
    }
    
    // 隐藏车辆信息面板
    _hideVehicleInfo() {
        const panel = document.getElementById('vehicle-info-panel');
        if (panel) {
            panel.classList.add('hidden');
        }
    }

    _refreshSelectedVehicleInfo() {
        if (!this.selectedVehicleId) return;
        const vehicle = this.vehicles.get(this.selectedVehicleId);
        if (vehicle) {
            this._showVehicleInfo(vehicle);
        }
    }

    _calculateRemainingDistance(vehicle) {
        const path = vehicle.path || [];
        if (!path.length) return 0;
        const currentIndex = Math.max(vehicle.path_index || 0, 0);
        let remaining = 0;
        const nextPoint = path[currentIndex];
        if (nextPoint) {
            remaining += this._distanceMeters(vehicle.position || nextPoint, nextPoint);
        }
        for (let i = currentIndex; i < path.length - 1; i++) {
            remaining += this._distanceMeters(path[i], path[i + 1]);
        }
        return remaining;
    }

    _distanceMeters(a, b) {
        if (!a || !b) return 0;
        const toRad = Math.PI / 180;
        const lat1 = a[1] * toRad;
        const lat2 = b[1] * toRad;
        const dLat = (b[1] - a[1]) * toRad;
        const dLng = (b[0] - a[0]) * toRad;
        const hav = Math.sin(dLat / 2) ** 2 + Math.cos(lat1) * Math.cos(lat2) * Math.sin(dLng / 2) ** 2;
        return 2 * 6378137 * Math.atan2(Math.sqrt(hav), Math.sqrt(1 - hav));
    }

    _describeRouteMode(routeMode) {
        if (routeMode === 'gaode') {
            return '真实道路 (高德)';
        }
        return '内部规划';
    }
}

// 创建全局实例
window.vehicleManager = new VehicleManager();