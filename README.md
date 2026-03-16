# 🗑️ mysql-batch-delete

> 安全分批删除 MySQL 历史数据，避免 binlog 缓存溢出

[![Python](https://img.shields.io/badge/Python-3.8+-3776AB?style=flat&logo=python&logoColor=white)](https://www.python.org/downloads/)
[![MySQL](https://img.shields.io/badge/MySQL-5.7%2B-4479A1?style=flat&logo=mysql&logoColor=white)](https://www.mysql.com/)
[![License](https://img.shields.io/badge/License-MIT-green.svg)](LICENSE)
[![Code Style](https://img.shields.io/badge/code%20style-black-000000.svg)](https://github.com/psf/black)

---

## 📖 项目简介

`mysql-batch-delete` 是一个轻量级 Python 脚本，用于**按天分批删除 MySQL 数据库中的历史数据**。

🎯 **核心目标**：解决大批量删除数据时，因单次事务过大导致的 **binlog 缓存溢出（Error 1197）** 问题。

### ✨ 核心特性

- 🔁 **按天分批**：逐日删除，避免单次事务锁定表过久
- 📉 **自动降级**：检测到 binlog 缓存溢出时，自动减半批次大小重试
- 🔐 **安全配置**：环境变量管理敏感信息，支持 `.env` 文件
- 🛡️ **注入防护**：表名/字段名白名单校验，防止 SQL 注入
- 📊 **进度可视**：实时输出删除进度，长任务自动暂停防压垮
- 🧩 **零依赖扩展**：纯脚本设计，无需复杂框架，开箱即用

---

## 🚀 快速开始

### 1️⃣ 环境要求

- Python 3.8+
- MySQL 5.7+ / MariaDB 10.2+
- 网络可达目标数据库

### 2️⃣ 克隆项目

```bash
git clone https://github.com/yuxiuliang/mysql-batch-delete.git
cd mysql-batch-delete
```

### 3️⃣ 安装依赖

```bash
pip install -r requirements.txt
```

### 4️⃣ 配置环境变量

```bash
# 复制配置模板
cp .env.example .env

# 编辑 .env 文件，填写你的数据库信息
# 推荐使用 VS Code / Notepad++，保存为 UTF-8 无 BOM 格式
```

### 5️⃣ 运行脚本

```bash
# 基础运行（使用 .env 配置）
python batch_delete.py

# 或临时覆盖某个参数
DB_PASSWORD=YourPass python batch_delete.py

# 或全部通过命令行环境变量
export DB_HOST=192.168.1.100
export DB_PASSWORD=xxx
python batch_delete.py
```

---

## ⚙️ 配置说明

### 环境变量清单

| 变量名 | 说明 | 默认值 | 必填 |
|--------|------|--------|------|
| `DB_HOST` | 数据库主机地址 | `127.0.0.1` | 否 |
| `DB_PORT` | 数据库端口 | `3306` | 否 |
| `DB_USER` | 数据库用户名 | `root` | 否 |
| `DB_PASSWORD` | 数据库密码 | `""` | ✅ 生产必填 |
| `DB_DATABASE` | 目标数据库名 | - | ✅ |
| `DB_CHARSET` | 连接字符集 | `utf8mb4` | 否 |
| `START_DATE` | 删除起始日期（含） | `2025-01-01` | 否 |
| `END_DATE` | 删除结束日期（含） | `2025-12-31` | 否 |
| `TARGET_TABLE` | 目标表名 | - | ✅ |
| `TIME_COLUMN` | 时间字段名 | `created_time` | ✅ |
| `BATCH_SIZE` | 单次删除批次大小 | `10000` | 否 |
| `MIN_BATCH_SIZE` | 最小批次大小（降级下限） | `100` | 否 |
| `DAY_SLEEP_SECONDS` | 每天删除后休眠秒数 | `0.2` | 否 |
| `RETRY_SLEEP_SECONDS` | 重试时休眠秒数 | `1.0` | 否 |

> ⚠️ **注意**：`TARGET_TABLE` 和 `TIME_COLUMN` 仅支持字母、数字、下划线，脚本会自动校验。

### .env.example 模板

```env
# ===== 数据库配置 =====
DB_HOST=127.0.0.1
DB_PORT=3306
DB_USER=root
DB_PASSWORD=YourSecurePassword123!
DB_DATABASE=your_database
DB_CHARSET=utf8mb4

# ===== 删除范围 =====
START_DATE=2025-01-01
END_DATE=2025-03-31

# ===== 目标表配置 =====
TARGET_TABLE=your_table_name
TIME_COLUMN=created_time

# ===== 批次控制 =====
BATCH_SIZE=10000
MIN_BATCH_SIZE=100

# ===== 限流配置 =====
DAY_SLEEP_SECONDS=0.2
RETRY_SLEEP_SECONDS=1.0
```

---

## 📊 运行输出示例

```
[2025-01-01] 删除 8523 条，累计 8523 条
[2025-01-02] 删除 9102 条，累计 17625 条
[2025-01-03] 命中 1197，批次从 10000 下调为 5000 后重试
[2025-01-03] 删除 4821 条，累计 22446 条
[2025-01-04] 删除 7654 条，累计 30100 条
--- 已处理 30 天，暂停 2.0 秒 ---
[2025-01-31] 删除 5432 条，累计 285632 条

✅ 删除完成，总计删除：285632 条
```

---

## 🔐 安全最佳实践

### 1. 备份先行
删除前务必备份目标数据：
```bash
mysqldump -h$DB_HOST -u$DB_USER -p$DB_PASSWORD \
  $DB_DATABASE $TARGET_TABLE \
  --where="created_time >= '2025-01-01' AND created_time < '2025-02-01'" \
  > backup_202501.sql
```

### 2. 权限最小化
不要使用 root 账号，创建专用删除账号：
```sql
-- 创建专用账号
CREATE USER 'log_cleaner'@'%' IDENTIFIED BY 'StrongPass!2026';

-- 仅授予必要权限（按表授权更安全）
GRANT SELECT, DELETE ON your_database.your_table TO 'log_cleaner'@'%';

-- 刷新权限
FLUSH PRIVILEGES;
```

### 3. 避开业务高峰
- 建议在凌晨 2:00-6:00 执行
- 通过 `DAY_SLEEP_SECONDS` 增加间隔，降低数据库压力
- 监控 `SHOW ENGINE INNODB STATUS` 确认无锁等待

### 4. 测试验证
先小范围测试，确认无误后再全量执行：
```env
# 测试用 .env
START_DATE=2025-01-01
END_DATE=2025-01-01
BATCH_SIZE=100
```

---

## ❓ 常见问题

### Q: 报错 `Access denied for user 'xxx'@'xxx' (using password: NO)`
**A**: 密码未正确加载，请检查：
1. `.env` 文件中 `DB_PASSWORD` 是否已填写
2. 脚本是否调用了 `load_dotenv()`
3. 文件编码是否为 UTF-8 无 BOM

### Q: 频繁触发 `Error 1197: Multi-statement transaction required more than 'max_binlog_cache_size'`
**A**: binlog 缓存不足，解决方案：
1. 降低 `BATCH_SIZE`（如从 10000 → 1000）
2. 联系 DBA 调大 `max_binlog_cache_size`
3. 脚本会自动降级，但可能影响执行效率

### Q: 删除速度太慢
**A**: 可适当调整：
```env
# 增大批次（需确保不触发 1197）
BATCH_SIZE=50000

# 减少休眠时间
DAY_SLEEP_SECONDS=0

# 关闭长任务暂停（谨慎使用）
# 注释掉 LONG_PAUSE_INTERVAL_DAYS 相关逻辑
```

### Q: 中文乱码
**A**: 确认三点：
1. `.env` 文件保存为 **UTF-8 无 BOM**
2. `DB_CHARSET=utf8mb4`
3. 数据库/表字符集为 `utf8mb4`：
   ```sql
   SHOW CREATE TABLE your_table;
   ```

### Q: 如何断点续删？
**A**: 当前版本不支持，但可通过调整 `START_DATE` 实现：
```env
# 上次删到 2025-02-15，下次从 2025-02-16 开始
START_DATE=2025-02-16
END_DATE=2025-12-31
```

---

## 🛠️ 开发贡献

欢迎提交 Issue 或 Pull Request！🎉

### 本地开发流程

```bash
# 1. Fork 并克隆
git clone https://github.com/your-username/mysql-batch-delete.git
cd mysql-batch-delete

# 2. 创建虚拟环境
python -m venv venv
source venv/bin/activate  # Windows: venv\Scripts\activate

# 3. 安装依赖
pip install -r requirements.txt

# 4. 修改代码 + 测试
python batch_delete.py

# 5. 提交 PR
git add .
git commit -m "feat: add xxx feature"
git push origin your-branch
```

### 代码规范

- 遵循 [PEP 8](https://peps.python.org/pep-0008/)
- 使用 4 个空格缩进
- 函数/类添加文档字符串
- 关键逻辑添加中文注释

---

## 📄 许可证

本项目采用 [MIT License](LICENSE) 开源协议，你可以自由使用、修改和分发。

```
MIT License

Copyright (c) 2026 yuxinyuang

Permission is hereby granted, free of charge, to any person obtaining a copy
of this software and associated documentation files (the "Software"), to deal
in the Software without restriction, including without limitation the rights
to use, copy, modify, merge, publish, distribute, sublicense, and/or sell
copies of the Software, and to permit persons to whom the Software is
furnished to do so, subject to the following conditions:

The above copyright notice and this permission notice shall be included in all
copies or substantial portions of the Software.

THE SOFTWARE IS PROVIDED "AS IS", WITHOUT WARRANTY OF ANY KIND, EXPRESS OR
IMPLIED, INCLUDING BUT NOT LIMITED TO THE WARRANTIES OF MERCHANTABILITY,
FITNESS FOR A PARTICULAR PURPOSE AND NONINFRINGEMENT. IN NO EVENT SHALL THE
AUTHORS OR COPYRIGHT HOLDERS BE LIABLE FOR ANY CLAIM, DAMAGES OR OTHER
LIABILITY, WHETHER IN AN ACTION OF CONTRACT, TORT OR OTHERWISE, ARISING FROM,
OUT OF OR IN CONNECTION WITH THE SOFTWARE OR THE USE OR OTHER DEALINGS IN THE
SOFTWARE.
```

---

## 👤 作者

**余炘洋**  
🔗 [GitHub](https://github.com/yuxiuliang)  

> 💡 如果这个项目帮到了你，欢迎 ⭐️ Star 支持！

---

## 🔄 更新日志

### v1.0.0 (2026-03-04)
- ✅ 初始版本发布
- ✅ 按天分批删除 + 自动降级机制
- ✅ 环境变量配置 + SQL 注入防护
- ✅ 进度输出 + 长任务暂停

---

> 📌 **温馨提示**：生产环境使用前，请务必在测试环境充分验证！数据安全无小事 🔐
