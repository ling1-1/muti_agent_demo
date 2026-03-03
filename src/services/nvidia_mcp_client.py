import os
import time
import asyncio
import logging
import httpx
from typing import Dict, Any, Optional, Tuple

logger = logging.getLogger(__name__)


class NvidiaEcosystemClient:
    """Unified client for NVIDIA ecosystem API calls with retry and rate limiting."""

    # 默认配置
    DEFAULT_TIMEOUT = 300  # 5 minutes
    DEFAULT_MAX_RETRIES = 3
    DEFAULT_RETRY_DELAY = 1.0  # seconds
    DEFAULT_RPM = 60  # requests per minute

    def __init__(self):
        self._default_model = "nvidia-kimi-2.5"
        self._rate_limits: Dict[str, list] = {}
        self._lock = asyncio.Lock()
        self._base_endpoint = "https://integrate.api.nvidia.com/v1/chat/completions"

        # 从环境变量读取配置
        self._timeout = int(os.getenv("NVIDIA_TIMEOUT", self.DEFAULT_TIMEOUT))
        self._max_retries = int(os.getenv("NVIDIA_MAX_RETRIES", self.DEFAULT_MAX_RETRIES))
        self._retry_delay = float(os.getenv("NVIDIA_RETRY_DELAY", self.DEFAULT_RETRY_DELAY))

        logger.info(f"NvidiaEcosystemClient initialized: timeout={self._timeout}s, max_retries={self._max_retries}")

    def set_default_model(self, model_name: str) -> bool:
        """设置默认模型"""
        self._default_model = model_name
        logger.debug(f"Default model set to: {model_name}")
        return True

    async def _check_rate_limit(self, model_name: str, rpm: int = DEFAULT_RPM) -> bool:
        """检查速率限制（滑动窗口算法）"""
        now = time.time()
        async with self._lock:
            timestamps = self._rate_limits.get(model_name, [])
            # 保留60秒内的请求
            window = [t for t in timestamps if now - t < 60]
            if len(window) >= rpm:
                logger.warning(f"Rate limit exceeded for model: {model_name}")
                return False
            window.append(now)
            self._rate_limits[model_name] = window
            return True

    def _get_proxy_config(self) -> Optional[str]:
        """获取代理配置，支持 NO_PROXY 排除。"""
        if os.getenv("PROXY_ENABLED", "false").lower() != "true":
            return None
        
        # 检查 NVIDIA API 是否在 NO_PROXY 列表中
        no_proxy = os.getenv("NO_PROXY", "")
        if no_proxy:
            no_proxy_list = [p.strip().lower() for p in no_proxy.split(",")]
            # 检查 nvidia.com 或 integrate.api.nvidia.com 是否被排除
            for pattern in no_proxy_list:
                if "nvidia" in pattern:
                    logger.debug("NVIDIA API bypassing proxy (in NO_PROXY list)")
                    return None
        
        return os.getenv("HTTPS_PROXY") or os.getenv("HTTP_PROXY")

    def _get_api_key(self) -> Optional[str]:
        """获取 NVIDIA API Key"""
        return os.getenv("NVIDIA_API_KEY") or os.getenv("NV_API_KEY")

    def _create_client(self) -> httpx.AsyncClient:
        """创建 HTTP 客户端"""
        proxy_cfg = self._get_proxy_config()
        return httpx.AsyncClient(timeout=self._timeout, proxy=proxy_cfg)

    async def call(
        self,
        model_name: Optional[str],
        method: Optional[str],
        payload: Dict[str, Any],
        rpm: int = DEFAULT_RPM,
        fallback: bool = True,
        fallback_method: Optional[str] = None
    ) -> Dict[str, Any]:
        """
        调用 NVIDIA API
        
        Args:
            model_name: 模型名称 (如 "moonshotai/kimi-k2.5")
            method: 方法类型 (未使用，保留兼容性)
            payload: 请求参数
            rpm: 每分钟请求限制
            fallback: 是否在失败时回退到本地 MCP
            fallback_method: 回退方法名称
            
        Returns:
            包含 success, content, error 等字段的字典
        """
        model = model_name or self._default_model

        # 速率限制检查
        allowed = await self._check_rate_limit(model, rpm=rpm)
        if not allowed:
            return {"success": False, "error": "Rate limit exceeded", "model": model}

        # 准备请求
        api_key = self._get_api_key()
        if not api_key:
            logger.error("Missing NVIDIA_API_KEY or NV_API_KEY")
            return {"success": False, "error": "Missing API key", "model": model}

        merged = {**payload, "model": model}
        headers = {
            "Content-Type": "application/json",
            "Authorization": f"Bearer {api_key}"
        }

        # 带重试的请求
        last_error = ""
        for attempt in range(self._max_retries):
            try:
                async with self._create_client() as client:
                    logger.debug(f"Calling NVIDIA API: model={model}, attempt={attempt + 1}")
                    resp = await client.post(self._base_endpoint, json=merged, headers=headers)

                    if resp.status_code == 200:
                        data = resp.json()
                        content, finish_reason = self._extract_openai_content(data)
                        logger.info(f"NVIDIA API call successful: model={model}")
                        return {
                            "success": True,
                            "content": content,
                            "finish_reason": finish_reason,
                            "model": model
                        }

                    # 处理错误响应
                    error_detail = self._parse_error_response(resp)
                    last_error = f"HTTP {resp.status_code}: {error_detail}"
                    logger.warning(f"NVIDIA API error (attempt {attempt + 1}): {last_error}")

                    # 对于 4xx 错误（客户端错误），不重试
                    if 400 <= resp.status_code < 500:
                        break

            except httpx.ConnectError as e:
                last_error = f"Connection error: {e}"
                logger.warning(f"Connection error (attempt {attempt + 1}): {e}")
            except httpx.ReadTimeout as e:
                last_error = f"Timeout after {self._timeout}s: {e}"
                logger.warning(f"Timeout (attempt {attempt + 1}): {e}")
            except Exception as e:
                last_error = f"Unexpected error: {e}"
                logger.error(f"Unexpected error (attempt {attempt + 1}): {e}", exc_info=True)
                break

            # 重试前等待
            if attempt < self._max_retries - 1:
                await asyncio.sleep(self._retry_delay * (attempt + 1))

        # 所有重试失败，尝试 fallback
        if fallback:
            logger.info(f"Attempting fallback for model={model}")
            return await self._call_fallback(model, merged, method, fallback_method, last_error)

        return {"success": False, "error": last_error, "model": model}

    def _parse_error_response(self, resp: httpx.Response) -> str:
        """解析错误响应"""
        try:
            error_data = resp.json()
            if isinstance(error_data, dict):
                error_info = error_data.get("error", {})
                if isinstance(error_info, dict):
                    return error_info.get("message", str(error_info))
                return str(error_info)
            return str(error_data)
        except Exception:
            return resp.text[:500]

    def _extract_openai_content(self, data: Dict[str, Any]) -> Tuple[str, str]:
        """从 OpenAI 格式响应中提取内容"""
        choices = data.get("choices") or []
        if not choices:
            logger.warning("Empty choices in response")
            return "", "unknown"

        choice = choices[0]
        message = choice.get("message") or {}
        content = message.get("content")

        # 兼容 text 格式响应
        if content is None:
            content = choice.get("text", "")

        finish_reason = choice.get("finish_reason") or "unknown"
        return content or "", finish_reason

    async def _call_fallback(
        self,
        model: str,
        payload: Dict[str, Any],
        method: Optional[str],
        fallback_method: Optional[str],
        primary_error: str
    ) -> Dict[str, Any]:
        """回退到本地 MCP 服务"""
        url = os.getenv("LOCAL_MCP_URL", "http://127.0.0.1:8000/mcp/v1")
        rpc_method = fallback_method or "mcp.chat.completions"
        body = {
            "jsonrpc": "2.0",
            "id": int(time.time()),
            "method": rpc_method,
            "params": {"model": model, "method": method, "payload": payload}
        }

        try:
            async with self._create_client() as client:
                logger.info(f"Calling fallback MCP: {url}")
                resp = await client.post(url, json=body)
                resp.raise_for_status()

                data = resp.json()
                result = data.get("result") or {}
                logger.info(f"Fallback successful for model={model}")

                return {
                    "success": True,
                    "content": result.get("content", ""),
                    "finish_reason": result.get("finish_reason", "fallback"),
                    "model": result.get("model", model),
                    "fallback": True
                }
        except Exception as e:
            logger.error(f"Fallback failed: {e}")
            return {
                "success": False,
                "error": f"Primary: {primary_error}; Fallback: {e}",
                "model": model
            }


# 全局单例
nvidia_mcp_client = NvidiaEcosystemClient()
