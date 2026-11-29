from __future__ import annotations

import re
from dataclasses import dataclass

from sqlalchemy.engine import URL, make_url

_TEST_DATABASE_NAME = re.compile(r"(?:^|[_-])test(?:$|[_-])", re.IGNORECASE)


@dataclass(frozen=True)
class IsolatedDatabaseTarget:
    test_database_name: str
    business_database_name: str


def database_name_from_url(database_url: str) -> str:
    parsed = make_url(database_url)
    if not parsed.drivername.startswith("postgresql"):
        raise ValueError("测试数据库必须使用 PostgreSQL URL")
    if not parsed.database:
        raise ValueError("数据库 URL 缺少数据库名")
    return parsed.database


def is_test_database_url(database_url: str) -> bool:
    try:
        database_name = database_name_from_url(database_url)
    except ValueError:
        return False
    return _TEST_DATABASE_NAME.search(database_name) is not None


def _database_identity(database_url: str) -> tuple[str, str | None, int | None, str]:
    parsed: URL = make_url(database_url)
    return parsed.drivername, parsed.host, parsed.port, parsed.database or ""


def validate_test_database_url(
    test_database_url: str,
    business_database_url: str,
) -> IsolatedDatabaseTarget:
    if not test_database_url.strip():
        raise ValueError("TEST_DATABASE_URL 必须显式配置")
    if not business_database_url.strip():
        raise ValueError("DATABASE_URL 未配置，无法执行共享数据库保护")

    test_name = database_name_from_url(test_database_url)
    business_name = database_name_from_url(business_database_url)
    if test_name == business_name:
        raise ValueError("TEST_DATABASE_URL 不能与 DATABASE_URL 使用同一数据库")
    if not _TEST_DATABASE_NAME.search(test_name):
        raise ValueError("测试数据库名必须包含 _test 标识")
    if _database_identity(test_database_url) == _database_identity(business_database_url):
        raise ValueError("TEST_DATABASE_URL 不能与 DATABASE_URL 指向同一数据库端点")

    return IsolatedDatabaseTarget(
        test_database_name=test_name,
        business_database_name=business_name,
    )
