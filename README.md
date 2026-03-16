# mysql-batch-delete

🗑️ 安全分批删除 MySQL 历史数据，避免 binlog 缓存溢出

[![Python](https://img.shields.io/badge/Python-3.8+-blue.svg)](https://python.org)
[![License](https://img.shields.io/badge/License-MIT-green.svg)](LICENSE)
[![PyPI](https://img.shields.io/badge/pymysql-1.1.0-orange.svg)](https://pypi.org/project/PyMySQL/)

## ✨ 特性

- 🔁 按天分批删除，避免单次事务过大
- 📉 自动检测 binlog 缓存溢出（Error 1197），动态降级批次大小
- 🔐 环境变量配置，敏感信息不硬编码
- 🛡️ 表名/字段名校验，防止 SQL 注入
- 📊 实时输出删除进度，支持长任务暂停

## 🚀 快速开始

### 1. 克隆项目
```bash
git clone https://github.com/yuxiyuang/mysql-batch-delete.git
cd mysql-batch-delete
