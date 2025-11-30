/**
 * 高德地图模块
 */
class MapManager {
    constructor(containerId) {
        this.containerId = containerId;
        this.map = null;
        this.vehicleMarkers = new Map();
        this.pathPolylines = new Map();
        this.trailPolylines = new Map();
        this.trailHistory = new Map();
        this.trailsEnabled = true;
        this.trailMaxPoints = 400;
        this.playerMarker = null;
        this.isAdversarialMode = false;
        this.center = [116.397428, 39.90923];
    }
    
    init(center) {
        if (center) {
            this.center = center;
        }
        
        // 创建地图
        this.map = new AMap.Map(this.containerId, {
            zoom: 14,
            center: this.center,
            mapStyle: 'amap://styles/normal',
            features: ['bg', 'road', 'building', 'point']
        });
        
        // 添加控件
        AMap.plugin(['AMap.Scale'], () => {
            const scaleControl = new AMap.Scale();
            this.map.addControl(scaleControl);
        });
        
        // 地图点击事件
        this.map.on('click', (e) => {
            this._onMapClick(e);
        });
        
        // 鼠标移动事件（对抗模式）
        this.map.on('mousemove', (e) => {
            if (this.isAdversarialMode) {
                this._onMouseMove(e);
            }
        });
        
        console.log('地图初始化完成');
    }
    
    _onMapClick(e) {
        const lnglat = e.lnglat;
        console.log('地图点击:', lnglat.lng, lnglat.lat);
        
        // 触发自定义事件
        if (this.onMapClick) {
            this.onMapClick([lnglat.lng, lnglat.lat]);
        }
    }
    
    _onMouseMove(e) {
        const lnglat = e.lnglat;
        const position = [lnglat.lng, lnglat.lat];
        
        // 更新玩家标记位置
        this._updatePlayerMarker(position);
        
        // 发送位置到服务器（节流）
        this._throttledSendPlayerPosition(position);
    }
    
    _throttledSendPlayerPosition = this._throttle((position) => {
        window.wsClient.sendPlayerPosition(position);
    }, 200);
    
    _throttle(func, delay) {
        let lastCall = 0;
        return function(...args) {
            const now = Date.now();
            if (now - lastCall >= delay) {
                lastCall = now;
                func.apply(this, args);
            }
        };
    }
    
    _updatePlayerMarker(position) {
        if (!this.playerMarker) {
            // 创建玩家标记
            this.playerMarker = new AMap.Marker({
                position: position,
                content: '<div class="player-marker-icon">👤</div>',
                offset: new AMap.Pixel(-16, -16),
                zIndex: 200
            });
            this.map.add(this.playerMarker);
        } else {
            this.playerMarker.setPosition(position);
        }
    }
    
    setAdversarialMode(enabled) {
        this.isAdversarialMode = enabled;
        
        if (!enabled && this.playerMarker) {
            this.map.remove(this.playerMarker);
            this.playerMarker = null;
        }
    }
    
    // 车辆标记管理
    addVehicleMarker(vehicle) {
        const marker = new AMap.Marker({
            position: vehicle.position,
            content: this._createVehicleMarkerContent(vehicle),
            offset: new AMap.Pixel(-14, -14),
            zIndex: 100,
            extData: vehicle
        });
        
        marker.on('click', () => {
            if (this.onVehicleClick) {
                this.onVehicleClick(vehicle.id);
            }
        });
        
        this.map.add(marker);
        this.vehicleMarkers.set(vehicle.id, marker);
    }
    
    updateVehicleMarker(vehicle) {
        const marker = this.vehicleMarkers.get(vehicle.id);
        if (marker) {
            marker.setPosition(vehicle.position);
            marker.setContent(this._createVehicleMarkerContent(vehicle));
            marker.setExtData(vehicle);
        } else {
            this.addVehicleMarker(vehicle);
        }
        if (vehicle.status === 'arrived') {
            this.removeVehiclePath(vehicle.id);
        }
        this._updateVehicleTrail(vehicle);
        this._trimPathPolyline(vehicle.id, vehicle.position);
    }
    
    removeVehicleMarker(vehicleId) {
        const marker = this.vehicleMarkers.get(vehicleId);
        if (marker) {
            this.map.remove(marker);
            this.vehicleMarkers.delete(vehicleId);
        }
        
        // 同时移除路径
        this.removeVehiclePath(vehicleId);
        this._removeVehicleTrail(vehicleId);
    }
    
    _createVehicleMarkerContent(vehicle) {
        const statusClass = vehicle.status === 'moving' ? 'moving' : 
                          vehicle.status === 'arrived' ? 'arrived' : 'idle';
        const rotation = vehicle.heading || 0;
        
        return `
            <div class="vehicle-marker" data-id="${vehicle.id}">
                <div class="marker-icon" style="transform: rotate(${rotation}deg)">🚗</div>
                <div class="marker-label">${vehicle.id.substring(0, 4)}</div>
            </div>
        `;
    }
    
    // 路径管理
    updateVehiclePath(vehicleId, path) {
        // 移除旧路径
        this.removeVehiclePath(vehicleId);
        
        if (!path || path.length < 2) {
            return;
        }
        
        // 创建新路径
        const polyline = new AMap.Polyline({
            path: path,
            strokeColor: this._getPathColor(vehicleId),
            strokeWeight: 4,
            strokeOpacity: 0.8,
            strokeStyle: 'solid',
            lineJoin: 'round',
            lineCap: 'round',
            zIndex: 50
        });
        
        this.map.add(polyline);
        this.pathPolylines.set(vehicleId, polyline);
    }
    
    removeVehiclePath(vehicleId) {
        const polyline = this.pathPolylines.get(vehicleId);
        if (polyline) {
            this.map.remove(polyline);
            this.pathPolylines.delete(vehicleId);
        }
    }

    setTrailsEnabled(enabled) {
        this.trailsEnabled = Boolean(enabled);
        if (!this.trailsEnabled) {
            this._clearAllTrails();
        }
    }

    setTrailOptions(options = {}) {
        if (typeof options.maxPoints === 'number' && options.maxPoints > 10) {
            this.trailMaxPoints = options.maxPoints;
        }
        if (typeof options.enabled !== 'undefined') {
            this.setTrailsEnabled(options.enabled);
        }
    }

    _clearAllTrails() {
        this.trailPolylines.forEach(polyline => {
            if (this.map) {
                this.map.remove(polyline);
            }
        });
        this.trailPolylines.clear();
        this.trailHistory.clear();
    }

    _updateVehicleTrail(vehicle) {
        if (!this.trailsEnabled || !vehicle?.position) {
            return;
        }
        const history = this.trailHistory.get(vehicle.id) || [];
        const lastPoint = history[history.length - 1];
        const [lng, lat] = vehicle.position;
        if (!lastPoint || lastPoint[0] !== lng || lastPoint[1] !== lat) {
            history.push([lng, lat]);
            if (history.length > this.trailMaxPoints) {
                history.shift();
            }
            this.trailHistory.set(vehicle.id, history);
            let polyline = this.trailPolylines.get(vehicle.id);
            if (!polyline) {
                polyline = new AMap.Polyline({
                    path: history,
                    strokeColor: '#91d5ff',
                    strokeWeight: 3,
                    strokeOpacity: 0.8,
                    zIndex: 40
                });
                this.map.add(polyline);
                this.trailPolylines.set(vehicle.id, polyline);
            } else {
                polyline.setPath(history);
            }
        }
    }

    _removeVehicleTrail(vehicleId) {
        const polyline = this.trailPolylines.get(vehicleId);
        if (polyline) {
            this.map.remove(polyline);
        }
        this.trailPolylines.delete(vehicleId);
        this.trailHistory.delete(vehicleId);
    }

    _trimPathPolyline(vehicleId, position) {
        const polyline = this.pathPolylines.get(vehicleId);
        if (!polyline) return;
        const path = polyline.getPath();
        if (!path || path.length < 2) return;
        const target = new AMap.LngLat(position[0], position[1]);
        let closestIndex = 0;
        let minDist = Infinity;
        path.forEach((point, index) => {
            const dist = point.distance(target);
            if (dist < minDist) {
                minDist = dist;
                closestIndex = index;
            }
        });
        if (closestIndex > 0) {
            const trimmed = path.slice(closestIndex);
            if (trimmed.length >= 2) {
                polyline.setPath(trimmed);
            } else {
                this.removeVehiclePath(vehicleId);
            }
        }
    }
    
    _getPathColor(vehicleId) {
        // 根据车辆 ID 生成颜色
        const colors = [
            '#1890ff', '#52c41a', '#faad14', '#eb2f96',
            '#722ed1', '#13c2c2', '#fa541c', '#2f54eb'
        ];
        
        let hash = 0;
        for (let i = 0; i < vehicleId.length; i++) {
            hash = vehicleId.charCodeAt(i) + ((hash << 5) - hash);
        }
        
        return colors[Math.abs(hash) % colors.length];
    }
    
    // 交通数据可视化
    updateTrafficData(trafficData) {
        // 交通图层会自动更新
        // 这里可以添加额外的交通可视化
        
        const roads = trafficData.roads || [];
        
        roads.forEach(road => {
            if (road.polyline && road.polyline.length > 1) {
                // 可以添加自定义的交通线段
            }
        });
    }
    
    // 地图控制
    zoomIn() {
        this.map.zoomIn();
    }
    
    zoomOut() {
        this.map.zoomOut();
    }
    
    setCenter(center) {
        this.center = center;
        this.map.setCenter(center);
    }
    
    fitView() {
        const markers = Array.from(this.vehicleMarkers.values());
        if (markers.length > 0) {
            this.map.setFitView(markers);
        } else {
            this.map.setCenter(this.center);
            this.map.setZoom(14);
        }
    }
    
    // 清理
    clearAll() {
        // 清除所有车辆标记
        this.vehicleMarkers.forEach((marker) => {
            this.map.remove(marker);
        });
        this.vehicleMarkers.clear();
        
        // 清除所有路径
        this.pathPolylines.forEach((polyline) => {
            this.map.remove(polyline);
        });
        this.pathPolylines.clear();
        this._clearAllTrails();
        
        // 清除玩家标记
        if (this.playerMarker) {
            this.map.remove(this.playerMarker);
            this.playerMarker = null;
        }
    }
}

// 创建全局实例
window.mapManager = new MapManager('map');