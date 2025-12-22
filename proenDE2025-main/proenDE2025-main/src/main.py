from logging import getLogger
from logging.config import dictConfig
from logging.handlers import RotatingFileHandler
from pathlib import Path
from logging import getLogger
import socket
import requests

from yaml import load as loadYaml, FullLoader

from urllib.parse import quote
from contextlib import asynccontextmanager
from fastapi import FastAPI, status, Request
from fastapi.staticfiles import StaticFiles
from fastapi.responses import RedirectResponse
from uvicorn import run as uvicornrun
from apscheduler.schedulers.background import BackgroundScheduler

from routerUser import routerUser, routerPublic
from routerPages import routerPages, routerPublicPages

from fileServer import FileServerContentBicycle, FileServerContentRawFrame
import auth

ASSETSDIR = Path("src/assets/")
PORT = 8080

logger = getLogger("uvicorn.root")

def getIPs() -> dict[str, str]:
    s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    s.connect(("8.8.8.8", 80))
    localIP = s.getsockname()[0]
    s.close()
    globalIP = requests.get("https://ifconfig.me", verify=False).text
    return {"local": localIP, "global": globalIP}


@asynccontextmanager
async def lifespan(app: FastAPI):
    logger.info("starting server start event")
    scheduler = BackgroundScheduler()
    scheduler.add_job(FileServerContentBicycle.runSome, "interval", args=[10], minutes=0.5)
    scheduler.start()
    yield
    # logger.info("starting server start event")

app = FastAPI(lifespan=lifespan)

@app.middleware("http")
async def redirect401ToLogin(request: Request, call_next):
    response = await call_next(request)
    path = request.url.path
    is_api_like = path.startswith(("/api", "/openapi.json", "/docs", "redoc"))
    wants_html = "text/html" in request.headers.get("accept", "").lower()
    is_safe_method = request.method in ("GET", "HEAD")
    if (
        response.status_code == 401
        and wants_html
        and is_safe_method
        and not is_api_like
    ):
        return RedirectResponse(
            url="/loginpage",
            status_code=303
        )

    return response

app.include_router(routerUser)
app.include_router(routerPublic)
app.include_router(routerPublicPages)
app.include_router(routerPages)
app.mount("/js", StaticFiles(directory=ASSETSDIR.joinpath("js/")), name="js")
app.mount("/image", StaticFiles(directory=ASSETSDIR.joinpath("image/")), name="image")
app.mount("/css", StaticFiles(directory=ASSETSDIR.joinpath("css/")), name="css")

if __name__ == "__main__":
    with open(Path("configs/log_conf.yaml"), "r", encoding="UTF-8") as configFile:
        dictConfig(loadYaml(configFile.read(), FullLoader))
    for handler in getLogger().handlers:
        if isinstance(handler, RotatingFileHandler):
            handler.doRollover()
    if not Path("configs/personal.json").exists():
        if input("first time running this project? do you wish to run setup? y/N ") == "y":
            import setup
            setup.main()
        else:
            print("you may encounter error")
    ips = getIPs()
    print(f"local IP: http://{ips["local"]}:{PORT}")
    print(f"global IP: http://{ips["global"]}:{PORT}")
    uvicornrun(
        "main:app",
        reload=True,
        host="0.0.0.0",
        port=PORT,
        log_config="configs/log_conf.yaml",
    )
