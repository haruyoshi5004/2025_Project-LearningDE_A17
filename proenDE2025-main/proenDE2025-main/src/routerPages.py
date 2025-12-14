from pathlib import Path
from typing import Optional

from fastapi import APIRouter, Request, Depends, HTTPException, status
from fastapi.templating import Jinja2Templates
from fastapi.responses import HTMLResponse, RedirectResponse, JSONResponse

from logging import getLogger

from schemas import User, BicycleDetect
from auth import ACCESS_TOKEN_COOKIE_NAME


loggerUvicorn = getLogger("uvicorn.debug")

routerPublicPages = APIRouter()
routerPages = APIRouter(dependencies=[Depends(User.require)])
templates = Jinja2Templates(directory=Path("src/HTMLtemplates"))


@routerPages.get("/", response_class=HTMLResponse)
async def root(request: Request):
    return templates.TemplateResponse("index.jinja", {"request": request})


@routerPublicPages.get("/loginpage", response_class=HTMLResponse)
async def login(request: Request):
    return templates.TemplateResponse("login.jinja", {"request": request})


@routerPages.get("/bycycle_list", response_class=HTMLResponse)
async def bycycle_list(request: Request):
    return templates.TemplateResponse("bycycle_list.jinja", {"request": request})


@routerPages.get("/bycycle_map", response_class=HTMLResponse)
async def bycycle_map(request: Request):
    return templates.TemplateResponse("bycycle_map.jinja", {"request": request})


@routerPages.get("/detail", response_class=HTMLResponse)
async def detail(
    request: Request,
    bicycleDetect: Optional[BicycleDetect] = Depends(BicycleDetect.getOne),
):
    loggerUvicorn.debug(bicycleDetect)

    if bicycleDetect is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND)
    return templates.TemplateResponse(
        "detail.jinja", {"request": request, "bicycleDetect": bicycleDetect}
    )


@routerPages.get("/edit", response_class=HTMLResponse)
async def edit(
    request: Request,
    bicycleDetect: Optional[BicycleDetect] = Depends(BicycleDetect.getOne),
):
    if bicycleDetect is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND)
    return templates.TemplateResponse(
        "edit.jinja", {"request": request, "bicycleDetect": bicycleDetect}
    )


@routerPages.get("/data_upload", response_class=HTMLResponse)
async def data_upload(request: Request):
    return templates.TemplateResponse("deta_upload.jinja", {"request": request})


@routerPages.get("/new_register", response_class=HTMLResponse)
async def register(request: Request):
    return templates.TemplateResponse("new_register.jinja", {"request": request})


@routerPages.get("/logout", response_class=RedirectResponse)
async def logout(request: Request) -> RedirectResponse:
    response = RedirectResponse("/")
    response.delete_cookie(
        ACCESS_TOKEN_COOKIE_NAME,
        httponly=True,
        samesite="lax",
        path="/",
    )
    return response
