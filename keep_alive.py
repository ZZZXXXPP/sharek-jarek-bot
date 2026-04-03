from aiohttp import web
import asyncio
import logging

logger = logging.getLogger("sharek")

async def health(request):
    return web.Response(text="OK - Sharek Jarek Bot Running")

async def start_keepalive(port=8080):
    app = web.Application()
    app.router.add_get("/", health)
    app.router.add_get("/health", health)
    runner = web.AppRunner(app)
    await runner.setup()
    site = web.TCPSite(runner, "0.0.0.0", port)
    await site.start()
    logger.info(f"Keep-alive server on port {port}")
