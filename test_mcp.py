#!/usr/bin/env python3
"""测试 NVIDIA MCP 的脚本 - 测试指定模型"""

import os
import sys
import asyncio
import httpx
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from dotenv import load_dotenv
load_dotenv()

async def test_specific_models():
    """测试用户指定的模型"""
    print("=" * 70)
    print("测试指定模型")
    print("=" * 70)
    
    api_key = os.getenv("NVIDIA_API_KEY") or os.getenv("NV_API_KEY")
    if not api_key:
        print("❌ 错误: 未设置 NVIDIA_API_KEY")
        return
    
    endpoint = "https://integrate.api.nvidia.com/v1/chat/completions"
    headers = {
        "Content-Type": "application/json",
        "Authorization": f"Bearer {api_key}"
    }
    
    # 用户要求的模型
    models = [
        "deepseek-ai/deepseek-v3.2",
        "deepseek-ai/deepseek-v3.1", 
        "deepseek-ai/deepseek-v3",
        "moonshotai/kimi-k2.5",
        "z-ai/glm5",
        "z-ai/glm-4",
        "z-ai/glm-4-9b",
    ]
    
    working_models = []
    
    for model in models:
        print(f"\n测试: {model}")
        
        payload = {
            "model": model,
            "messages": [{"role": "user", "content": "Say OK"}],
            "max_tokens": 10,
            "temperature": 0.7
        }
        
        try:
            async with httpx.AsyncClient(timeout=30) as client:
                resp = await client.post(endpoint, json=payload, headers=headers)
                
                if resp.status_code == 200:
                    print(f"  ✅ 可用")
                    working_models.append(model)
                elif resp.status_code == 410:
                    print(f"  ❌ 已下线 (410)")
                elif resp.status_code == 404:
                    error = resp.json().get("detail", "Not found")[:50]
                    print(f"  ❌ 不存在 (404): {error}")
                else:
                    error = resp.text[:80]
                    print(f"  ❌ 错误 ({resp.status_code}): {error}")
                    
        except Exception as e:
            print(f"  ❌ 异常: {str(e)[:60]}")
    
    print(f"\n{'=' * 70}")
    print("✅ 可用的模型:")
    for m in working_models:
        print(f"   - {m}")
    print(f"\n共找到 {len(working_models)} 个可用模型")
    print("=" * 70)

if __name__ == "__main__":
    asyncio.run(test_specific_models())
