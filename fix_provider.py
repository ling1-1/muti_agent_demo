#!/usr/bin/env python3
"""修复 Provider 配置的脚本"""

import os
import sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from src.database import get_db
from src.models.llm_models import LLMProvider

def fix_kimi_provider():
    """修复 kimi-k2.5 provider 配置"""
    db = next(get_db())
    
    try:
        # 查找 kimi-k2.5 provider
        provider = db.query(LLMProvider).filter(
            (LLMProvider.name == 'kimi-k2.5') | 
            (LLMProvider.base_url.like('%build.nvidia.com%'))
        ).first()
        
        if provider:
            print(f"✅ 找到 Provider: {provider.name}")
            print(f"   当前 base_url: {provider.base_url}")
            print(f"   当前 api_key: {provider.api_key[:20]}...")
            
            # 更新配置
            provider.base_url = 'https://chat3.sorryios.ai/codex'
            provider.api_key = 'sk-1KPd0ho3f9bF8AzdsxBfcnqDqyX1vLG0'
            provider.provider_type = 'cc-switch'
            
            db.commit()
            print("\n✅ Provider 配置已更新！")
            print(f"   新 base_url: {provider.base_url}")
            print(f"   新 api_key: {provider.api_key[:20]}...")
        else:
            print("❌ 未找到 kimi-k2.5 provider")
            
            # 列出所有 provider
            print("\n现有的 Providers:")
            providers = db.query(LLMProvider).all()
            for p in providers:
                print(f"   - {p.name}: {p.base_url}")
                
    except Exception as e:
        print(f"❌ 错误: {e}")
        db.rollback()
    finally:
        db.close()

if __name__ == "__main__":
    fix_kimi_provider()
