/**
 * UI 交互模块
 */
class UIManager {
    constructor() {
        this.chatMessages = [];
        this.isLoading = false;
        this.trailPreferenceKey = 'multiUAV.trailsEnabled';
    }
    
    init() {
        this._bindEvents();
        this._initChat();
    }
    
    _bindEvents() {
        // 添加车辆按钮
        document.getElementById('btn-add-vehicle')?.addEventListener('click', () => {
            this._handleAddVehicle();
        });
        
        // 清空车辆按钮
        document.getElementById('btn-clear-vehicles')?.addEventListener('click', () => {
            this._handleClearVehicles();
        });
        
        // 模式选择
        document.getElementById('mode-select')?.addEventListener('change', (e) => {
            this._handleModeChange(e.target.value);
        });
        
        // 地图控制按钮
        document.getElementById('btn-zoom-in')?.addEventListener('click', () => {
            window.mapManager.zoomIn();
        });
        
        document.getElementById('btn-zoom-out')?.addEventListener('click', () => {
            window.mapManager.zoomOut();
        });
        
        document.getElementById('btn-center')?.addEventListener('click', () => {
            window.mapManager.fitView();
        });

        const trailToggle = document.getElementById('toggle-trails');
        if (trailToggle) {
            const stored = localStorage.getItem(this.trailPreferenceKey);
            const initial = stored === null ? true : stored === 'true';
            trailToggle.checked = initial;
            window.mapManager.setTrailsEnabled(initial);
            trailToggle.addEventListener('change', (e) => {
                const enabled = e.target.checked;
                window.mapManager.setTrailsEnabled(enabled);
                localStorage.setItem(this.trailPreferenceKey, String(enabled));
            });
        }

        const routingSelect = document.getElementById('routing-mode-select');
        if (routingSelect) {
            routingSelect.addEventListener('change', (e) => {
                const mode = e.target.value;
                window.wsClient.sendRoutingMode(mode);
            });
        }
        
        // 聊天输入
        const chatInput = document.getElementById('chat-input');
        const btnSend = document.getElementById('btn-send');
        
        chatInput?.addEventListener('keypress', (e) => {
            if (e.key === 'Enter' && !e.shiftKey) {
                e.preventDefault();
                this._handleSendMessage();
            }
        });
        
        btnSend?.addEventListener('click', () => {
            this._handleSendMessage();
        });
        
        // 地图点击
        window.mapManager.onMapClick = (position) => {
            this._handleMapClick(position);
        };
        
        // 车辆点击
        window.mapManager.onVehicleClick = (vehicleId) => {
            window.vehicleManager.selectVehicle(vehicleId);
        };
    }
    
    _initChat() {
        // 初始化聊天区域滚动
        this._scrollChatToBottom();
    }
    
    // 处理添加车辆
    _handleAddVehicle() {
        // 在地图中心添加车辆
        const center = window.mapManager.center;
        
        // 随机偏移
        const offset = 0.002;
        const position = [
            center[0] + (Math.random() - 0.5) * offset,
            center[1] + (Math.random() - 0.5) * offset
        ];
        
        window.wsClient.sendAddVehicle(position);
        this.showToast('正在添加车辆...');
    }
    
    // 处理清空车辆
    _handleClearVehicles() {
        if (window.vehicleManager.getVehicleCount() === 0) {
            this.showToast('没有车辆需要清空');
            return;
        }
        
        if (confirm('确定清空所有车辆？')) {
            const vehicles = window.vehicleManager.getAllVehicles();
            vehicles.forEach(v => {
                window.wsClient.sendRemoveVehicle(v.id);
            });
            window.vehicleManager.clearAll();
            window.mapManager.clearAll();
            this.showToast('已清空所有车辆');
        }
    }
    
    // 处理模式切换
    _handleModeChange(mode) {
        const isAdversarial = mode === 'adversarial';
        window.mapManager.setAdversarialMode(isAdversarial);
        window.wsClient.sendSetMode(mode);
        
        if (isAdversarial) {
            this.addChatMessage('system', '已切换到对抗模式，移动鼠标控制玩家位置');
        } else {
            this.addChatMessage('system', '已切换到普通模式');
        }
    }
    
    // 处理发送消息
    _handleSendMessage() {
        const input = document.getElementById('chat-input');
        const content = input.value.trim();
        
        if (!content) return;
        
        // 显示用户消息
        this.addChatMessage('user', content);
        
        // 发送到服务器
        window.wsClient.sendChat(content);
        
        // 清空输入
        input.value = '';
    }
    
    // 处理地图点击
    _handleMapClick(position) {
        const selectedVehicle = window.vehicleManager.selectedVehicleId;
        
        if (selectedVehicle) {
            // 为选中的车辆设置目标
            if (confirm(`将车辆 ${selectedVehicle.substring(0, 8)} 移动到此位置？`)) {
                window.wsClient.sendManualTask(selectedVehicle, position);
                this.showToast('任务已发送');
            }
        }
    }

    setRoutingMode(mode) {
        const routingSelect = document.getElementById('routing-mode-select');
        if (routingSelect && mode) {
            routingSelect.value = mode;
        }
    }
    
    // 添加聊天消息
    addChatMessage(type, content, extra = null) {
        const container = document.getElementById('chat-messages');
        if (!container) return;
        
        const message = document.createElement('div');
        message.className = `message ${type}`;
        
        const time = new Date().toLocaleTimeString();
        
        let extraHtml = '';
        if (extra) {
            if (extra.parsed) {
                extraHtml = `
                    <div class="message-extra">
                        <div class="parsed-info">
                            <span class="label">任务类型:</span>
                            <span class="value">${extra.parsed.task_type || '-'}</span>
                        </div>
                        ${extra.parsed.target_name ? `
                        <div class="parsed-info">
                            <span class="label">目标:</span>
                            <span class="value">${extra.parsed.target_name}</span>
                        </div>
                        ` : ''}
                        ${extra.parsed.vehicle_count ? `
                        <div class="parsed-info">
                            <span class="label">车辆数:</span>
                            <span class="value">${extra.parsed.vehicle_count}</span>
                        </div>
                        ` : ''}
                    </div>
                `;
            }
        }
        
        message.innerHTML = `
            <div class="message-content">${this._escapeHtml(content)}${extraHtml}</div>
            <div class="message-time">${time}</div>
        `;
        
        container.appendChild(message);
        this._scrollChatToBottom();
        
        this.chatMessages.push({ type, content, time });
    }
    
    // 更新连接状态
    updateConnectionStatus(connected) {
        const statusEl = document.getElementById('connection-status');
        if (!statusEl) return;
        
        const dot = statusEl.querySelector('.status-dot');
        const text = statusEl.querySelector('span:last-child');
        
        if (connected) {
            dot.classList.remove('disconnected');
            dot.classList.add('connected');
            text.textContent = '已连接';
        } else {
            dot.classList.remove('connected');
            dot.classList.add('disconnected');
            text.textContent = '未连接';
        }
    }
    
    // 更新统计信息
    updateStats(stats) {
        // 预留扩展：当前无交通相关统计
        return stats;
    }
    
    // 显示加载遮罩
    showLoading(text = '加载中...') {
        const overlay = document.getElementById('loading-overlay');
        const textEl = overlay?.querySelector('.loading-text');
        
        if (overlay) {
            overlay.classList.remove('hidden');
            if (textEl) {
                textEl.textContent = text;
            }
        }
        this.isLoading = true;
    }
    
    // 隐藏加载遮罩
    hideLoading() {
        const overlay = document.getElementById('loading-overlay');
        if (overlay) {
            overlay.classList.add('hidden');
        }
        this.isLoading = false;
    }
    
    // 显示提示
    showToast(message, duration = 2000) {
        // 创建 toast 元素
        const toast = document.createElement('div');
        toast.className = 'toast';
        toast.textContent = message;
        toast.style.cssText = `
            position: fixed;
            bottom: 100px;
            left: 50%;
            transform: translateX(-50%);
            padding: 12px 24px;
            background: rgba(0, 0, 0, 0.8);
            color: white;
            border-radius: 4px;
            font-size: 14px;
            z-index: 10000;
            animation: fadeInUp 0.3s ease;
        `;
        
        document.body.appendChild(toast);
        
        setTimeout(() => {
            toast.style.animation = 'fadeOutDown 0.3s ease';
            setTimeout(() => {
                document.body.removeChild(toast);
            }, 300);
        }, duration);
    }
    
    // 滚动聊天到底部
    _scrollChatToBottom() {
        const container = document.getElementById('chat-messages');
        if (container) {
            container.scrollTop = container.scrollHeight;
        }
    }
    
    // HTML 转义
    _escapeHtml(text) {
        const div = document.createElement('div');
        div.textContent = text;
        return div.innerHTML;
    }
}

// 添加 CSS 动画
const style = document.createElement('style');
style.textContent = `
    @keyframes fadeInUp {
        from {
            opacity: 0;
            transform: translateX(-50%) translateY(20px);
        }
        to {
            opacity: 1;
            transform: translateX(-50%) translateY(0);
        }
    }
    
    @keyframes fadeOutDown {
        from {
            opacity: 1;
            transform: translateX(-50%) translateY(0);
        }
        to {
            opacity: 0;
            transform: translateX(-50%) translateY(20px);
        }
    }
    
    .vehicle-item.selected {
        background: #e6f7ff !important;
        border-left: 3px solid #1890ff;
    }
    
    .info-row {
        display: flex;
        justify-content: space-between;
        padding: 6px 0;
        border-bottom: 1px solid #f0f0f0;
    }
    
    .info-label {
        color: #666;
        font-size: 12px;
    }
    
    .info-value {
        font-size: 12px;
        font-weight: 500;
    }
    
    .info-value.status-moving {
        color: #1890ff;
    }
    
    .info-value.status-arrived {
        color: #52c41a;
    }
    
    .message-extra {
        margin-top: 8px;
        padding-top: 8px;
        border-top: 1px dashed #d9d9d9;
    }
    
    .parsed-info {
        display: flex;
        gap: 8px;
        font-size: 12px;
        margin-bottom: 4px;
    }
    
    .parsed-info .label {
        color: #999;
    }
    
    .parsed-info .value {
        color: #1890ff;
        font-weight: 500;
    }
    
    .player-marker-icon {
        font-size: 32px;
        filter: drop-shadow(0 2px 4px rgba(0,0,0,0.3));
        animation: pulse 1.5s ease-in-out infinite;
    }
    
    @keyframes pulse {
        0%, 100% {
            transform: scale(1);
        }
        50% {
            transform: scale(1.1);
        }
    }
`;
document.head.appendChild(style);

// 创建全局实例
window.uiManager = new UIManager();