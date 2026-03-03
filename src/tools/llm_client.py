"""Unified LLM client supporting multiple providers and cc-switch."""

import json
import asyncio
import os
from typing import Dict, Any, Optional, List
import logging
from abc import ABC, abstractmethod
from pathlib import Path

# 显式加载 .env 文件
try:
    from dotenv import load_dotenv
    env_path = Path(__file__).parent.parent.parent / ".env"
    if env_path.exists():
        load_dotenv(env_path)
        logging.getLogger(__name__).info(f"Loaded .env from {env_path}")
    else:
        logging.getLogger(__name__).warning(f".env file not found at {env_path}")
except ImportError:
    pass

logger = logging.getLogger(__name__)


def _proxy_enabled() -> bool:
    """检查是否启用代理。"""
    if os.getenv("PROXY_ENABLED") is None:
        # 如果没有设置 PROXY_ENABLED，检查是否有代理环境变量
        return bool(os.getenv("HTTP_PROXY") or os.getenv("HTTPS_PROXY"))
    return os.getenv("PROXY_ENABLED", "").strip().lower() not in {"0", "false", "no", "off"}


def _should_bypass_proxy(url: str) -> bool:
    """检查 URL 是否应该绕过代理（在 NO_PROXY 列表中）。
    
    Args:
        url: 要检查的 URL 或域名
        
    Returns:
        True 表示应该绕过代理（不使用代理）
    """
    no_proxy = os.getenv("NO_PROXY", "")
    if not no_proxy:
        return False
    
    # 从 URL 提取主机名
    from urllib.parse import urlparse
    try:
        if "://" in url:
            parsed = urlparse(url)
            host = parsed.hostname or parsed.netloc.split(":")[0]
        else:
            host = url.split(":")[0].split("/")[0]
    except Exception:
        host = url
    
    # 检查 NO_PROXY 列表
    no_proxy_list = [p.strip().lower() for p in no_proxy.split(",")]
    host_lower = host.lower()
    
    for pattern in no_proxy_list:
        # 支持通配符 *.example.com
        if pattern.startswith("*."):
            domain = pattern[2:]
            if host_lower.endswith(domain) or host_lower == domain:
                return True
        # 精确匹配
        elif host_lower == pattern:
            return True
        # 子域名匹配（如 .example.com 匹配 api.example.com）
        elif pattern.startswith(".") and host_lower.endswith(pattern):
            return True
    
    return False


def _get_proxy_config(url: str = None) -> Optional[str]:
    """获取代理配置，支持按 URL 排除代理。
    
    Args:
        url: 目标 URL，用于检查是否应该绕过代理
        
    Returns:
        代理地址或 None（不使用代理）
    """
    if not _proxy_enabled():
        return None
    
    # 检查是否在排除列表中
    if url and _should_bypass_proxy(url):
        logger.debug(f"Bypassing proxy for: {url}")
        return None
    
    return os.getenv("HTTPS_PROXY") or os.getenv("HTTP_PROXY")


def _redact_headers(headers: Dict[str, str]) -> Dict[str, str]:
    redacted = dict(headers)
    if "Authorization" in redacted:
        redacted["Authorization"] = "Bearer ****"
    if "x-api-key" in redacted:
        redacted["x-api-key"] = "****"
    return redacted


class BaseLLMClient(ABC):
    """Base class for LLM clients."""

    def __init__(self, model_id: str, config: Dict[str, Any] = None):
        self.model_id = model_id
        self.config = config or {}

    @abstractmethod
    async def create_message(self, messages: List[Dict[str, str]], system: str = None, **kwargs) -> Dict[str, Any]:
        """Create a message completion."""
        pass


class AnthropicClient(BaseLLMClient):
    """Anthropic Claude client."""

    def __init__(self, model_id: str, api_key: str, base_url: str = None, config: Dict[str, Any] = None):
        super().__init__(model_id, config)
        import anthropic
        # 确保 base_url 被正确设置
        final_base_url = base_url or "https://api.anthropic.com"
        logger.info(f"AnthropicClient initialized with base_url: {final_base_url}")
        self.client = anthropic.Anthropic(
            api_key=api_key,
            base_url=final_base_url
        )

    async def create_message(self, messages: List[Dict[str, str]], system: str = None, **kwargs) -> Dict[str, Any]:
        """Create a message using Anthropic API."""
        max_tokens = kwargs.get("max_tokens", self.config.get("max_tokens", 4096))
        temperature = kwargs.get("temperature", self.config.get("temperature", 0.7))

        message = await asyncio.to_thread(
            self.client.messages.create,
            model=self.model_id,
            max_tokens=max_tokens,
            temperature=temperature,
            system=system,
            messages=messages
        )

        return {
            "content": message.content[0].text,
            "model": message.model,
            "usage": {
                "input_tokens": message.usage.input_tokens,
                "output_tokens": message.usage.output_tokens
            }
        }


class OpenAIClient(BaseLLMClient):
    """OpenAI GPT client."""

    def __init__(self, model_id: str, api_key: str, base_url: str = None, config: Dict[str, Any] = None):
        super().__init__(model_id, config)
        from openai import OpenAI
        import httpx
        self._base_url = base_url or "https://api.openai.com/v1"
        http_client = httpx.Client(proxy=_get_proxy_config(self._base_url))
        self.client = OpenAI(
            api_key=api_key,
            base_url=self._base_url,
            http_client=http_client
        )

    async def create_message(self, messages: List[Dict[str, str]], system: str = None, **kwargs) -> Dict[str, Any]:
        """Create a message using OpenAI API."""
        max_tokens = kwargs.get("max_tokens", self.config.get("max_tokens", 4096))
        temperature = kwargs.get("temperature", self.config.get("temperature", 0.7))

        # Add system message if provided
        formatted_messages = []
        if system:
            formatted_messages.append({"role": "system", "content": system})
        formatted_messages.extend(messages)

        # 调试：记录请求信息
        logger.info(f"OpenAI request - model: {self.model_id}")
        logger.info(f"OpenAI request - messages: {formatted_messages}")
        logger.info(f"OpenAI request - max_tokens: {max_tokens}, temperature: {temperature}")
        
        try:
            response = await asyncio.to_thread(
                self.client.chat.completions.create,
                model=self.model_id,
                messages=formatted_messages,
                max_tokens=max_tokens,
                temperature=temperature
            )
        except Exception as e:
            logger.error(f"OpenAI API error: {e}")
            raise

        # 调试：记录响应类型和内容
        logger.info(f"OpenAI response type: {type(response)}")
        logger.info(f"OpenAI response raw: {response}")
        
        # 如果响应有 model_dump 方法，打印完整内容
        if hasattr(response, 'model_dump'):
            logger.info(f"OpenAI response dict: {response.model_dump()}")

        # 如果响应是字符串（可能是错误信息），直接返回
        if isinstance(response, str):
            return {
                "content": response,
                "model": self.model_id,
                "usage": {"input_tokens": 0, "output_tokens": 0}
            }

        return {
            "content": response.choices[0].message.content,
            "model": response.model,
            "usage": {
                "input_tokens": response.usage.prompt_tokens,
                "output_tokens": response.usage.completion_tokens
            }
        }


class GoogleClient(BaseLLMClient):
    """Google Gemini client."""

    def __init__(self, model_id: str, api_key: str, base_url: str = None, config: Dict[str, Any] = None):
        super().__init__(model_id, config)
        import google.generativeai as genai
        genai.configure(api_key=api_key)
        self.client = genai.GenerativeModel(model_id)

    async def create_message(self, messages: List[Dict[str, str]], system: str = None, **kwargs) -> Dict[str, Any]:
        """Create a message using Google Gemini API."""
        max_tokens = kwargs.get("max_tokens", self.config.get("max_output_tokens", 8192))
        temperature = kwargs.get("temperature", self.config.get("temperature", 0.7))

        # Format messages for Gemini
        prompt_parts = []
        if system:
            prompt_parts.append(f"System: {system}\n\n")

        for msg in messages:
            role = msg.get("role", "user")
            content = msg.get("content", "")
            prompt_parts.append(f"{role.capitalize()}: {content}\n")

        prompt = "".join(prompt_parts)

        generation_config = {
            "max_output_tokens": max_tokens,
            "temperature": temperature
        }

        response = await asyncio.to_thread(
            self.client.generate_content,
            prompt,
            generation_config=generation_config
        )

        return {
            "content": response.text,
            "model": self.model_id,
            "usage": {
                "input_tokens": 0,  # Gemini doesn't provide token counts in the same way
                "output_tokens": 0
            }
        }


class CCSwitchClient(BaseLLMClient):
    """Client for cc-switch proxy that routes to multiple providers."""

    def __init__(self, model_id: str, base_url: str, api_key: str = None, config: Dict[str, Any] = None):
        super().__init__(model_id, config)
        self.base_url = base_url.rstrip('/')
        self.api_key = api_key

        # Determine provider type from model_id
        if "claude" in model_id.lower():
            self.provider_type = "anthropic"
        elif "gpt" in model_id.lower():
            self.provider_type = "openai"
        elif "gemini" in model_id.lower():
            self.provider_type = "google"
        else:
            self.provider_type = "unknown"

    async def create_message(self, messages: List[Dict[str, str]], system: str = None, **kwargs) -> Dict[str, Any]:
        """Create a message through cc-switch proxy."""
        import httpx

        max_tokens = kwargs.get("max_tokens", self.config.get("max_tokens", 4096))
        temperature = kwargs.get("temperature", self.config.get("temperature", 0.7))

        # Format request based on provider type
        if self.provider_type == "anthropic":
            # Anthropic format
            payload = {
                "model": self.model_id,
                "max_tokens": max_tokens,
                "temperature": temperature,
                "messages": messages
            }
            if system:
                payload["system"] = system

            headers = {
                "Content-Type": "application/json",
                "anthropic-version": "2023-06-01"
            }
            if self.api_key:
                headers["x-api-key"] = self.api_key

            endpoint = f"{self.base_url}/v1/messages"

        else:
            # OpenAI-compatible format (works for OpenAI and Gemini through cc-switch)
            formatted_messages = []
            if system:
                formatted_messages.append({"role": "system", "content": system})
            formatted_messages.extend(messages)

            payload = {
                "model": self.model_id,
                "messages": formatted_messages,
                "max_tokens": max_tokens,
                "temperature": temperature
            }

            headers = {
                "Content-Type": "application/json"
            }
            if self.api_key:
                headers["Authorization"] = f"Bearer {self.api_key}"

            endpoint = f"{self.base_url}/v1/chat/completions"

        # Make request
        async with httpx.AsyncClient(timeout=300.0, proxy=_get_proxy_config(endpoint)) as client:
            logger.info(f"Sending request to {endpoint}")
            logger.info(f"Headers: {_redact_headers(headers)}")
            logger.info(f"Payload: {payload}")
            response = await client.post(endpoint, json=payload, headers=headers)
            logger.info(f"Response status: {response.status_code}")
            logger.info(f"Response headers: {dict(response.headers)}")
            logger.info(f"Response content: {response.text[:500]}...")  # 只显示前500字符
            response.raise_for_status()
            try:
                data = response.json()
            except json.JSONDecodeError as e:
                logger.error(f"Failed to parse JSON response: {e}")
                logger.error(f"Response text: {response.text}")
                raise ValueError(f"Invalid JSON response from API: {response.text[:200]}")

        # Parse response based on provider type
        if self.provider_type == "anthropic":
            return {
                "content": data["content"][0]["text"],
                "model": data["model"],
                "usage": {
                    "input_tokens": data["usage"]["input_tokens"],
                    "output_tokens": data["usage"]["output_tokens"]
                }
            }
        else:
            return {
                "content": data["choices"][0]["message"]["content"],
                "model": data["model"],
                "usage": {
                    "input_tokens": data["usage"]["prompt_tokens"],
                    "output_tokens": data["usage"]["completion_tokens"]
                }
            }


class NvidiaMcpClient(BaseLLMClient):
    """NVIDIA MCP client (via /mcp/nvidia)."""

    def __init__(self, model_id: str, config: Dict[str, Any] = None):
        super().__init__(model_id, config)
        self.endpoint = os.getenv("MCP_NVIDIA_URL", "http://127.0.0.1:8000/mcp/nvidia")

    def _get_mcp_model_name(self) -> str:
        """获取 MCP 模型名称。
        
        优先使用 config 中配置的 mcp_model_name，
        否则使用 model_id 作为 NVIDIA API 的模型名称。
        """
        # 如果配置了 mcp_model_name，使用配置的值
        if self.config.get("mcp_model_name"):
            return self.config["mcp_model_name"]
        # 否则直接使用 model_id（如 moonshotai/kimi-k2.5）
        return self.model_id

    async def create_message(self, messages: List[Dict[str, str]], system: str = None, **kwargs) -> Dict[str, Any]:
        import httpx

        max_tokens = kwargs.get("max_tokens", self.config.get("max_tokens", 4096))
        temperature = kwargs.get("temperature", self.config.get("temperature", 0.7))
        method = self.config.get("mcp_method", "chat/completions")
        mcp_model = self._get_mcp_model_name()

        formatted_messages = []
        if system:
            formatted_messages.append({"role": "system", "content": system})
        formatted_messages.extend(messages)

        payload = {
            "model": self.model_id,
            "messages": formatted_messages,
            "max_tokens": max_tokens,
            "temperature": temperature
        }

        body = {
            "model_name": mcp_model,
            "method": method,
            "payload": payload,
            "rpm": self.config.get("rpm", 60),
            "fallback": self.config.get("mcp_fallback", False)
        }

        async with httpx.AsyncClient(timeout=300.0, proxy=_get_proxy_config(self.endpoint)) as client:
            resp = await client.post(self.endpoint, json=body)
            resp.raise_for_status()
            data = resp.json()
            return {
                "content": data.get("content", ""),
                "model": data.get("model", self.model_id),
                "usage": {"input_tokens": 0, "output_tokens": 0}
            }


class LLMClientFactory:
    """Factory for creating LLM clients."""

    @staticmethod
    def _normalize_openai_base_url(base_url: Optional[str]) -> Optional[str]:
        if not base_url:
            return base_url
        base = base_url.rstrip("/")
        if base.endswith("/v1"):
            return base
        return f"{base}/v1"

    @staticmethod
    def create_client(
        provider_type: str,
        model_id: str,
        api_key: str = None,
        base_url: str = None,
        config: Dict[str, Any] = None
    ) -> BaseLLMClient:
        """Create an LLM client based on provider type.

        Args:
            provider_type: Type of provider ("anthropic", "openai", "google", "cc-switch")
            model_id: Model identifier
            api_key: API key for authentication
            base_url: Base URL for API (optional, uses default if not provided)
            config: Additional configuration

        Returns:
            Configured LLM client
        """
        if provider_type == "cc-switch":
            if not base_url:
                # Try to get from environment or use default
                base_url = os.getenv("CC_SWITCH_URL", "http://localhost:8001")
            base_url = LLMClientFactory._normalize_openai_base_url(base_url)
            return CCSwitchClient(model_id, base_url, api_key, config)

        elif provider_type == "anthropic":
            if not api_key:
                api_key = os.getenv("ANTHROPIC_API_KEY")
            # 优先使用传入的 base_url，如果没有则从环境变量读取，最后使用默认值
            if not base_url:
                base_url = os.getenv("ANTHROPIC_BASE_URL")
            if not base_url:
                base_url = "https://api.anthropic.com"
            logger.info(f"Creating AnthropicClient with base_url: {base_url}")
            return AnthropicClient(model_id, api_key, base_url, config)

        elif provider_type == "openai":
            if not api_key:
                api_key = os.getenv("OPENAI_API_KEY")
            base_url = LLMClientFactory._normalize_openai_base_url(base_url)
            return OpenAIClient(model_id, api_key, base_url, config)

        elif provider_type == "google":
            if not api_key:
                api_key = os.getenv("GOOGLE_API_KEY")
            return GoogleClient(model_id, api_key, base_url, config)

        else:
            raise ValueError(f"Unsupported provider type: {provider_type}")

    @staticmethod
    def create_from_db_model(db_model: Any, db_provider: Any) -> BaseLLMClient:
        """Create client from database model and provider.

        Args:
            db_model: LLMModel database object
            db_provider: LLMProvider database object

        Returns:
            Configured LLM client
        """
        # 对于 anthropic provider，优先使用环境变量中的 base_url（支持第三方代理）
        base_url = db_provider.base_url
        if db_provider.provider_type == "anthropic":
            env_base_url = os.getenv("ANTHROPIC_BASE_URL")
            if env_base_url:
                logger.info(f"Using ANTHROPIC_BASE_URL from environment: {env_base_url}")
                base_url = env_base_url
            else:
                logger.info(f"Using base_url from database: {base_url}")

        logger.info(f"Creating client for provider: {db_provider.provider_type}, model: {db_model.model_id}, base_url: {base_url}")

        return LLMClientFactory.create_client(
            provider_type=db_provider.provider_type,
            model_id=db_model.model_id,
            api_key=db_provider.api_key,
            base_url=base_url,
            config=db_model.config
        )
