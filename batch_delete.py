# -*- coding: utf-8 -*-
"""
按天分批删除日志，避免单次事务过大导致 binlog 缓存溢出。
@author 余炘洋
@date 2026-03-04
"""

from __future__ import annotations

import os
import re
import time
from datetime import datetime, timedelta
from typing import Dict, Iterator, Tuple

import pymysql
from pymysql.connections import Connection
from pymysql.cursors import Cursor

DEFAULT_START_DATE = "2025-01-01"
DEFAULT_END_DATE = "2025-12-31"
DEFAULT_BATCH_SIZE = 10000
DEFAULT_MIN_BATCH_SIZE = 100
DEFAULT_DAY_SLEEP_SECONDS = 0.2
DEFAULT_RETRY_SLEEP_SECONDS = 1.0
LONG_PAUSE_INTERVAL_DAYS = 30
LONG_PAUSE_SECONDS = 2.0
DEFAULT_CHARSET = "utf8mb4"
DATE_ONLY_FORMAT = "%Y-%m-%d"
IDENTIFIER_PATTERN = re.compile(r"^[A-Za-z0-9_]+$")
MYSQL_ERROR_BINLOG_CACHE_EXCEEDED = 1197


class DeleteLogError(RuntimeError):
    """
    删除日志业务异常。
    @author 余炘洋
    @date 2026-03-04
    """


def parse_date(date_text: str) -> datetime:
    """
    将日期字符串解析为日期对象。
    @author 余炘洋
    @date 2026-03-04
    """
    try:
        return datetime.strptime(date_text, DATE_ONLY_FORMAT)
    except ValueError as error:
        raise DeleteLogError(f"日期格式非法，请使用 YYYY-MM-DD：{date_text}") from error


def ensure_identifier(value: str, field_name: str) -> str:
    """
    校验表名和字段名，防止拼接 SQL 时出现非法标识符。
    @author 余炘洋
    @date 2026-03-04
    """
    if not value or not IDENTIFIER_PATTERN.match(value):
        raise DeleteLogError(f"{field_name} 非法，仅支持字母、数字与下划线：{value}")
    return value


def parse_positive_int(value_text: str, field_name: str) -> int:
    """
    解析正整数配置。
    @author 余炘洋
    @date 2026-03-04
    """
    try:
        value = int(value_text)
    except ValueError as error:
        raise DeleteLogError(f"{field_name} 必须是正整数，当前值：{value_text}") from error
    if value <= 0:
        raise DeleteLogError(f"{field_name} 必须大于 0，当前值：{value}")
    return value


def parse_non_negative_float(value_text: str, field_name: str) -> float:
    """
    解析非负浮点数配置。
    @author 余炘洋
    @date 2026-03-04
    """
    try:
        value = float(value_text)
    except ValueError as error:
        raise DeleteLogError(f"{field_name} 必须是数字，当前值：{value_text}") from error
    if value < 0:
        raise DeleteLogError(f"{field_name} 不能小于 0，当前值：{value}")
    return value


def load_db_config() -> Dict[str, object]:
    """
    从环境变量加载数据库连接配置。
    @author 余炘洋
    @date 2026-03-04
    """
    return {
        "host": os.getenv("DB_HOST", "127.0.0.1"),
        "port": parse_positive_int(os.getenv("DB_PORT", "3306"), "DB_PORT"),
        "user": os.getenv("DB_USER", "root"),
        "password": os.getenv("DB_PASSWORD", ""),
        "database": os.getenv("DB_DATABASE", "cloudpivot_140_2"),
        "charset": os.getenv("DB_CHARSET", DEFAULT_CHARSET),
        "autocommit": False,
    }


def iter_day_ranges(start_date: datetime, end_date: datetime) -> Iterator[Tuple[datetime, datetime]]:
    """
    生成闭区间日期范围内的逐日时间窗口。
    @author 余炘洋
    @date 2026-03-04
    """
    current_date = start_date
    while current_date <= end_date:
        next_date = current_date + timedelta(days=1)
        yield current_date, next_date
        current_date = next_date


def delete_one_day(
    connection: Connection,
    cursor: Cursor,
    table_name: str,
    time_column: str,
    day_start: datetime,
    day_end: datetime,
    batch_size: int,
    min_batch_size: int,
    retry_sleep_seconds: float,
) -> int:
    """
    删除单日数据，按批次循环直至该日无剩余记录。
    @author 余炘洋
    @date 2026-03-04
    """
    if min_batch_size > batch_size:
        raise DeleteLogError(
            f"MIN_BATCH_SIZE 不能大于 BATCH_SIZE：{min_batch_size} > {batch_size}"
        )

    sql = (
        f"DELETE FROM `{table_name}` "
        f"WHERE `{time_column}` >= %s AND `{time_column}` < %s "
        f"LIMIT %s"
    )
    day_deleted = 0
    current_batch_size = batch_size
    day_start_text = day_start.strftime("%Y-%m-%d 00:00:00")
    day_end_text = day_end.strftime("%Y-%m-%d 00:00:00")

    while True:
        try:
            cursor.execute(sql, (day_start_text, day_end_text, current_batch_size))
        except pymysql.err.OperationalError as error:
            connection.rollback()
            error_code = error.args[0] if error.args else None
            if error_code != MYSQL_ERROR_BINLOG_CACHE_EXCEEDED:
                raise
            if current_batch_size <= min_batch_size:
                raise DeleteLogError(
                    f"日期 {day_start.date()} 在批次 {current_batch_size} 仍触发 1197，"
                    "请联系 DBA 调整 max_binlog_cache_size"
                ) from error
            next_batch_size = max(min_batch_size, current_batch_size // 2)
            if next_batch_size == current_batch_size:
                next_batch_size = current_batch_size - 1
            print(
                f"[{day_start.date()}] 命中 1197，批次从 {current_batch_size} 下调为 "
                f"{next_batch_size} 后重试"
            )
            current_batch_size = next_batch_size
            time.sleep(retry_sleep_seconds)
            continue
        deleted_count = cursor.rowcount
        connection.commit()
        if deleted_count <= 0:
            break
        day_deleted += deleted_count
    return day_deleted


def main() -> None:
    """
    脚本入口：按天分批删除并输出进度。
    @author 余炘洋
    @date 2026-03-04
    """
    from dotenv import load_dotenv
    load_dotenv()  # 确保先加载
    start_date = parse_date(os.getenv("START_DATE", DEFAULT_START_DATE))
    end_date = parse_date(os.getenv("END_DATE", DEFAULT_END_DATE))
    if start_date > end_date:
        raise DeleteLogError(
            f"START_DATE 不能晚于 END_DATE：{start_date.strftime(DATE_ONLY_FORMAT)} > {end_date.strftime(DATE_ONLY_FORMAT)}"
        )

    table_name = ensure_identifier(
        os.getenv("TARGET_TABLE", "i5hxq_visitor_manage_mode_rz"),
        "TARGET_TABLE",
    )
    time_column = ensure_identifier(os.getenv("TIME_COLUMN", "createdTime"), "TIME_COLUMN")
    batch_size = parse_positive_int(os.getenv("BATCH_SIZE", str(DEFAULT_BATCH_SIZE)), "BATCH_SIZE")
    min_batch_size = parse_positive_int(
        os.getenv("MIN_BATCH_SIZE", str(DEFAULT_MIN_BATCH_SIZE)),
        "MIN_BATCH_SIZE",
    )
    day_sleep_seconds = parse_non_negative_float(
        os.getenv("DAY_SLEEP_SECONDS", str(DEFAULT_DAY_SLEEP_SECONDS)),
        "DAY_SLEEP_SECONDS",
    )
    retry_sleep_seconds = parse_non_negative_float(
        os.getenv("RETRY_SLEEP_SECONDS", str(DEFAULT_RETRY_SLEEP_SECONDS)),
        "RETRY_SLEEP_SECONDS",
    )
    connection = pymysql.connect(**load_db_config())
    cursor = connection.cursor()

    total_deleted = 0
    day_count = 0
    try:
        for day_start, day_end in iter_day_ranges(start_date, end_date):
            day_deleted = delete_one_day(
                connection=connection,
                cursor=cursor,
                table_name=table_name,
                time_column=time_column,
                day_start=day_start,
                day_end=day_end,
                batch_size=batch_size,
                min_batch_size=min_batch_size,
                retry_sleep_seconds=retry_sleep_seconds,
            )
            total_deleted += day_deleted
            day_count += 1
            print(f"[{day_start.date()}] 删除 {day_deleted} 条，累计 {total_deleted} 条")
            if day_count % LONG_PAUSE_INTERVAL_DAYS == 0:
                print(f"--- 已处理 {day_count} 天，暂停 {LONG_PAUSE_SECONDS} 秒 ---")
                time.sleep(LONG_PAUSE_SECONDS)
            else:
                time.sleep(day_sleep_seconds)
        print(f"\n删除完成，总计删除：{total_deleted} 条")
    except Exception as error:
        connection.rollback()
        raise DeleteLogError(f"删除过程中发生异常：{error}") from error
    finally:
        cursor.close()
        connection.close()


if __name__ == "__main__":
    main()
