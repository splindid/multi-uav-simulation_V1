"""
主入口文件
"""
import asyncio
import logging
from websocket_server import WebSocketServer
from config import Config

# 配置日志
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s'
)
logger = logging.getLogger(__name__)

async def main():
    """主函数"""
    logger.info("启动多无人车智能仿真系统...")
    
    # 创建 WebSocket 服务器
    server = WebSocketServer(Config.WS_HOST, Config.WS_PORT)
    
    try:
        await server.start()
    except KeyboardInterrupt:
        logger.info("系统关闭...")
    except Exception as e:
        logger.error(f"系统错误: {e}")
        raise

if __name__ == "__main__":
    asyncio.run(main())