from fastapi import HTTPException


def fail(code: str, message: str, status: int = 400):
    raise HTTPException(status, detail={"code": code, "message": message})


def require(condition, code="INVALID", message="请求不符合业务规则", status=400):
    if not condition:
        fail(code, message, status)
