import re
from .errors import require


def text(data, key, *, default=None, minimum=1, maximum=200):
    value = data.get(key, default)
    require(isinstance(value, str), "VALIDATION", f"{key}须为文本")
    value = value.strip()
    require(minimum <= len(value) <= maximum, "VALIDATION", f"{key}长度须为{minimum}至{maximum}")
    return value


def integer(data, key, *, default=None, minimum=0, maximum=100000000000):
    value = data.get(key, default)
    require(type(value) is int and minimum <= value <= maximum, "VALIDATION", f"{key}须为{minimum}至{maximum}的整数")
    return value


def boolean(data, key, default=False):
    value = data.get(key, default)
    require(type(value) is bool, "VALIDATION", f"{key}须为布尔值")
    return value


def phone(data):
    value = text(data, "phone", maximum=30)
    require(re.fullmatch(r"[+0-9 ()-]{5,30}", value), "PHONE", "联系电话格式无效")
    return value


def coordinates(data):
    result = {}
    for key, limit in (("latitude", 90), ("longitude", 180)):
        value = data.get(key)
        require(value is None or (type(value) in (float, int) and -limit <= value <= limit), "COORDINATES", "坐标超出有效范围")
        result[key] = value
    require((result["latitude"] is None) == (result["longitude"] is None), "COORDINATES", "经纬度必须成对提供")
    return result


def allowed(data, names):
    require(isinstance(data, dict) and not (set(data) - set(names)), "UNKNOWN_FIELDS", "请求包含未支持字段: " + ",".join(sorted(set(data) - set(names))))
