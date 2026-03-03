# 错误日志收集系统

## 功能概述

这个系统会自动收集和存储应用程序中的错误、警告和异常信息，方便你随时查看而无需手动从终端复制。

## 存储位置

错误日志默认存储在：`./logs/errors/`

文件格式：
- `error_YYYYMMDD_HHMMSS.log` - 当前日志文件
- `error_YYYYMMDD_HHMMSS.log.gz` - 压缩的旧日志文件

## 日志格式

每条日志记录包含以下信息：
```json
{
  "timestamp": "2026-02-19T10:30:00.123456",
  "level": "ERROR",
  "logger": "src.agents.developer",
  "message": "错误信息",
  "context": {
    "workflow_id": "xxx",
    "task_id": "xxx"
  },
  "exception": {
    "type": "ValueError",
    "message": "具体错误描述",
    "traceback": ["..."]
  }
}
```

## 前端界面

### 访问方式
在左侧导航栏点击 **"错误日志"** 菜单项

### 功能特性

1. **统计面板**
   - 显示错误总数、警告总数、严重错误数
   - 显示统计周期

2. **筛选功能**
   - 按日志级别筛选（严重/错误/警告）
   - 按来源筛选（如 `src.agents.developer`）
   - 按关键词搜索
   - 按时间范围筛选（1天/7天/30天/90天）
   - 设置显示条数（50/100/200/500条）

3. **错误详情**
   - 点击任意错误行可查看详情
   - 显示完整的异常堆栈跟踪
   - 显示上下文信息

4. **操作按钮**
   - **刷新**: 重新加载错误日志
   - **下载**: 将错误日志导出为文本文件
   - **清理**: 删除指定天数之前的旧日志

## API 端点

### 查询错误日志
```
GET /api/errors?level=ERROR&days=7&limit=100
```

参数：
- `level`: 日志级别过滤 (ERROR, WARNING, CRITICAL)
- `logger`: 日志来源过滤
- `keyword`: 关键词搜索
- `days`: 查询最近几天的日志
- `limit`: 返回条数限制

### 获取错误统计
```
GET /api/errors/summary?days=7
```

### 下载错误日志
```
GET /api/errors/download?days=7
```

### 清理旧日志
```
DELETE /api/errors/cleanup?days=7
```

## 在代码中使用

### 记录错误
```python
from src.utils.error_collector import log_error, log_warning, log_critical

# 记录错误
log_error("Something went wrong", exception=e, workflow_id="wf_123", task_id="task_456")

# 记录警告
log_warning("This is a warning", agent="developer")

# 记录严重错误
log_critical("Critical failure", exception=e)
```

### 查询错误
```python
from src.utils.error_collector import get_error_collector

collector = get_error_collector()

# 查询最近7天的错误
errors = collector.query(level="ERROR", days=7, limit=100)

# 获取统计摘要
summary = collector.get_summary(days=7)
```

## 自动功能

1. **日志轮转**
   - 单个日志文件超过 10MB 时自动创建新文件
   - 旧文件自动压缩为 `.gz` 格式

2. **自动清理**
   - 默认保留 30 天的日志
   - 最多保留 10 个日志文件

3. **自动捕获**
   - 自动捕获所有 WARNING 级别及以上的日志
   - 自动捕获未处理的异常

## 故障排查

如果看不到错误日志：

1. 检查后端是否正常启动
2. 检查 `logs/errors/` 目录是否存在且有写入权限
3. 查看后端控制台是否有初始化日志：`Error collector initialized`

如果需要帮助，你可以：
1. 直接在前端下载错误日志文件发给我
2. 或者告诉我错误日志中显示的内容