"""
错误日志收集和存储系统
自动捕获应用中的错误并存储到文件，方便后续查看和分析
"""

import json
import logging
import os
import sys
import traceback
from datetime import datetime, timedelta
from pathlib import Path
from typing import Dict, Any, List, Optional
from threading import Lock
import gzip
import shutil


class ErrorCollector:
    """
    错误日志收集器
    
    功能：
    1. 自动捕获并存储错误信息到文件
    2. 支持日志轮转（按大小或时间）
    3. 提供查询接口
    4. 自动清理旧日志
    
    存储格式：JSON Lines (每行一个JSON对象)
    {
        "timestamp": "2026-02-19T10:30:00.123456",
        "level": "ERROR",
        "logger": "src.agents.developer",
        "message": "错误信息",
        "exception": "完整的异常堆栈",
        "context": {
            "workflow_id": "xxx",
            "task_id": "xxx",
            "agent": "developer"
        }
    }
    """
    
    _instance = None
    _lock = Lock()
    
    def __new__(cls, *args, **kwargs):
        """单例模式确保只有一个收集器实例"""
        if cls._instance is None:
            with cls._lock:
                if cls._instance is None:
                    cls._instance = super().__new__(cls)
                    cls._instance._initialized = False
        return cls._instance
    
    def __init__(
        self,
        log_dir: str = "./logs/errors",
        max_file_size: int = 10 * 1024 * 1024,  # 10MB
        max_files: int = 10,
        retention_days: int = 30
    ):
        if self._initialized:
            return
            
        self.log_dir = Path(log_dir)
        self.log_dir.mkdir(parents=True, exist_ok=True)
        
        self.max_file_size = max_file_size
        self.max_files = max_files
        self.retention_days = retention_days
        
        self.current_file: Optional[Path] = None
        self.current_size = 0
        self.file_handle = None
        self.write_lock = Lock()
        
        # 初始化日志文件
        self._rotate_file()
        
        # 设置异常钩子捕获未处理异常
        self._setup_exception_hook()
        
        # 安装日志处理器
        self._install_logging_handler()
        
        self._initialized = True
        
        self.info(f"ErrorCollector initialized. Log directory: {self.log_dir}")
    
    def _get_log_files(self) -> List[Path]:
        """获取所有错误日志文件，按时间排序"""
        if not self.log_dir.exists():
            return []
        files = sorted(
            [f for f in self.log_dir.glob("error_*.log*")],
            key=lambda x: x.stat().st_mtime,
            reverse=True
        )
        return files
    
    def _rotate_file(self):
        """轮转日志文件"""
        with self.write_lock:
            # 关闭当前文件
            if self.file_handle:
                self.file_handle.close()
                self.file_handle = None
            
            # 压缩旧文件
            if self.current_file and self.current_file.exists():
                self._compress_old_file(self.current_file)
            
            # 清理过期文件
            self._cleanup_old_files()
            
            # 创建新文件
            timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
            self.current_file = self.log_dir / f"error_{timestamp}.log"
            self.file_handle = open(self.current_file, 'a', encoding='utf-8')
            self.current_size = self.current_file.stat().st_size if self.current_file.exists() else 0
    
    def _compress_old_file(self, file_path: Path):
        """压缩旧日志文件"""
        try:
            gz_path = file_path.with_suffix('.log.gz')
            with open(file_path, 'rb') as f_in:
                with gzip.open(gz_path, 'wb') as f_out:
                    shutil.copyfileobj(f_in, f_out)
            file_path.unlink()  # 删除原文件
        except Exception as e:
            print(f"Failed to compress log file: {e}")
    
    def _cleanup_old_files(self):
        """清理过期和过多的日志文件"""
        try:
            files = self._get_log_files()
            now = datetime.now()
            
            for file_path in files:
                # 检查文件修改时间
                mtime = datetime.fromtimestamp(file_path.stat().st_mtime)
                if now - mtime > timedelta(days=self.retention_days):
                    file_path.unlink(missing_ok=True)
                    continue
                
                # 检查文件数量
                if len(files) > self.max_files:
                    file_path.unlink(missing_ok=True)
                    
        except Exception as e:
            print(f"Failed to cleanup old files: {e}")
    
    def _check_rotation(self):
        """检查是否需要轮转"""
        if self.current_size >= self.max_file_size:
            self._rotate_file()
    
    def _write_entry(self, entry: Dict[str, Any]):
        """写入一条日志记录"""
        with self.write_lock:
            self._check_rotation()
            
            if not self.file_handle:
                self._rotate_file()
            
            json_line = json.dumps(entry, ensure_ascii=False, default=str) + '\n'
            self.file_handle.write(json_line)
            self.file_handle.flush()
            self.current_size += len(json_line.encode('utf-8'))
    
    def collect(
        self,
        level: str,
        message: str,
        logger_name: str = "",
        exception: Optional[Exception] = None,
        context: Optional[Dict[str, Any]] = None
    ):
        """
        收集一条错误/警告日志
        
        Args:
            level: 日志级别 (ERROR, WARNING, CRITICAL)
            message: 日志消息
            logger_name: 日志来源
            exception: 异常对象
            context: 上下文信息（如 workflow_id, task_id 等）
        """
        entry = {
            "timestamp": datetime.now().isoformat(),
            "level": level,
            "logger": logger_name,
            "message": message,
            "context": context or {}
        }
        
        if exception:
            entry["exception"] = {
                "type": type(exception).__name__,
                "message": str(exception),
                "traceback": traceback.format_exception(
                    type(exception), exception, exception.__traceback__
                ) if exception.__traceback__ else []
            }
        
        self._write_entry(entry)
    
    def error(self, message: str, exception: Optional[Exception] = None, context: Optional[Dict[str, Any]] = None):
        """记录错误"""
        self.collect("ERROR", message, context=context, exception=exception)
    
    def warning(self, message: str, context: Optional[Dict[str, Any]] = None):
        """记录警告"""
        self.collect("WARNING", message, context=context)
    
    def critical(self, message: str, exception: Optional[Exception] = None, context: Optional[Dict[str, Any]] = None):
        """记录严重错误"""
        self.collect("CRITICAL", message, context=context, exception=exception)
    
    def info(self, message: str, context: Optional[Dict[str, Any]] = None):
        """记录信息（主要用于系统事件）"""
        self.collect("INFO", message, context=context)
    
    def query(
        self,
        level: Optional[str] = None,
        logger: Optional[str] = None,
        start_time: Optional[datetime] = None,
        end_time: Optional[datetime] = None,
        keyword: Optional[str] = None,
        limit: int = 100
    ) -> List[Dict[str, Any]]:
        """
        查询错误日志
        
        Args:
            level: 过滤日志级别
            logger: 过滤日志来源
            start_time: 开始时间
            end_time: 结束时间
            keyword: 关键词搜索
            limit: 返回条数限制
            
        Returns:
            匹配的日志条目列表
        """
        results = []
        files = self._get_log_files()
        
        # 包括压缩文件
        gz_files = sorted(
            [f for f in self.log_dir.glob("error_*.log.gz")],
            key=lambda x: x.stat().st_mtime,
            reverse=True
        )
        files.extend(gz_files)
        
        for file_path in files:
            if len(results) >= limit:
                break
                
            try:
                # 处理压缩文件
                if file_path.suffix == '.gz':
                    with gzip.open(file_path, 'rt', encoding='utf-8') as f:
                        lines = f.readlines()
                else:
                    with open(file_path, 'r', encoding='utf-8') as f:
                        lines = f.readlines()
                
                for line in reversed(lines):  # 从后往前读，最新的在前
                    if len(results) >= limit:
                        break
                        
                    try:
                        entry = json.loads(line.strip())
                        
                        # 应用过滤条件
                        if level and entry.get("level") != level:
                            continue
                        if logger and not entry.get("logger", "").startswith(logger):
                            continue
                        if keyword and keyword not in json.dumps(entry):
                            continue
                        if start_time:
                            entry_time = datetime.fromisoformat(entry.get("timestamp", ""))
                            if entry_time < start_time:
                                continue
                        if end_time:
                            entry_time = datetime.fromisoformat(entry.get("timestamp", ""))
                            if entry_time > end_time:
                                continue
                        
                        results.append(entry)
                    except json.JSONDecodeError:
                        continue
                        
            except Exception as e:
                print(f"Failed to read log file {file_path}: {e}")
        
        return results
    
    def get_summary(self, days: int = 7) -> Dict[str, Any]:
        """
        获取错误统计摘要
        
        Args:
            days: 统计最近几天的数据
            
        Returns:
            统计信息字典
        """
        since = datetime.now() - timedelta(days=days)
        entries = self.query(start_time=since, limit=10000)
        
        summary = {
            "total_errors": 0,
            "total_warnings": 0,
            "total_critical": 0,
            "by_logger": {},
            "recent_errors": entries[:10],
            "period_days": days
        }
        
        for entry in entries:
            level = entry.get("level", "")
            logger = entry.get("logger", "unknown")
            
            if level == "ERROR":
                summary["total_errors"] += 1
            elif level == "WARNING":
                summary["total_warnings"] += 1
            elif level == "CRITICAL":
                summary["total_critical"] += 1
            
            summary["by_logger"][logger] = summary["by_logger"].get(logger, 0) + 1
        
        return summary
    
    def clear_old_logs(self, days: int = 7):
        """清理指定天数之前的日志"""
        cutoff = datetime.now() - timedelta(days=days)
        files = self._get_log_files()
        
        deleted_count = 0
        for file_path in files:
            try:
                mtime = datetime.fromtimestamp(file_path.stat().st_mtime)
                if mtime < cutoff:
                    file_path.unlink(missing_ok=True)
                    deleted_count += 1
            except Exception as e:
                print(f"Failed to delete {file_path}: {e}")
        
        self.info(f"Cleared {deleted_count} old log files")
        return deleted_count
    
    def _setup_exception_hook(self):
        """设置未捕获异常钩子"""
        original_hook = sys.excepthook
        
        def custom_excepthook(exc_type, exc_value, exc_traceback):
            # 记录未捕获的异常
            self.collect(
                level="CRITICAL",
                message=f"Uncaught exception: {exc_value}",
                logger_name="system",
                exception=exc_value,
                context={"type": "uncaught_exception"}
            )
            # 调用原始钩子
            original_hook(exc_type, exc_value, exc_traceback)
        
        sys.excepthook = custom_excepthook
    
    def _install_logging_handler(self):
        """安装日志处理器，自动捕获 logging 的错误"""
        class ErrorCollectorHandler(logging.Handler):
            def __init__(self, collector):
                super().__init__(level=logging.WARNING)
                self.collector = collector
            
            def emit(self, record):
                try:
                    if record.levelno >= logging.WARNING:
                        context = {
                            "pathname": record.pathname,
                            "lineno": record.lineno,
                            "funcName": record.funcName
                        }
                        # 提取额外的上下文信息（如果有）
                        if hasattr(record, "workflow_id"):
                            context["workflow_id"] = record.workflow_id
                        if hasattr(record, "task_id"):
                            context["task_id"] = record.task_id
                        if hasattr(record, "agent"):
                            context["agent"] = record.agent
                        
                        exc_info = None
                        if record.exc_info:
                            exc_info = record.exc_info[1]
                        
                        self.collector.collect(
                            level=record.levelname,
                            message=record.getMessage(),
                            logger_name=record.name,
                            exception=exc_info,
                            context=context
                        )
                except Exception:
                    pass
        
        # 添加到根日志器
        handler = ErrorCollectorHandler(self)
        logging.getLogger().addHandler(handler)


# 全局实例
_error_collector: Optional[ErrorCollector] = None


def get_error_collector() -> ErrorCollector:
    """获取全局错误收集器实例"""
    global _error_collector
    if _error_collector is None:
        _error_collector = ErrorCollector()
    return _error_collector


def init_error_collector(log_dir: str = "./logs/errors", **kwargs) -> ErrorCollector:
    """
    初始化错误收集器
    
    Args:
        log_dir: 日志存储目录
        **kwargs: 其他配置参数
        
    Returns:
        ErrorCollector 实例
    """
    global _error_collector
    _error_collector = ErrorCollector(log_dir=log_dir, **kwargs)
    return _error_collector


# 便捷函数
def log_error(message: str, exception: Optional[Exception] = None, **context):
    """记录错误"""
    collector = get_error_collector()
    collector.error(message, exception=exception, context=context)


def log_warning(message: str, **context):
    """记录警告"""
    collector = get_error_collector()
    collector.warning(message, context=context)


def log_critical(message: str, exception: Optional[Exception] = None, **context):
    """记录严重错误"""
    collector = get_error_collector()
    collector.critical(message, exception=exception, context=context)
