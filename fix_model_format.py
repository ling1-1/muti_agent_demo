#!/usr/bin/env python3
"""修复模型配置为 Anthropic 格式"""

import os
import sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from src.database import get_db
from src.models.llm_models import LLMProvider, LLMModel

def fix_model_format():
    """将模型配置改为 anthropic 格式"""
    db = next(get_db())
    
    try:
        # 查找 kimi-k2.5 相关配置
        provider = db.query(LLMProvider).filter(
            LLMProvider.name == 'kimi-k2.5'
        ).first()
        
        if provider:
            print(f"✅ 找到 Provider: {provider.name}")
            print(f"   当前类型: {provider.provider_type}")
            print(f"   当前 URL: {provider.base_url}")
            
            # 改为 anthropic 类型（使用 /v1/messages 端点）
            provider.provider_type = 'anthropic'
            provider.base_url = 'https://chat3.sorryios.ai/codex'
            
            # 同时更新模型 ID
            model = db.query(LLMModel).filter(
                LLMModel.name == 'kimi-k2.5'
            ).first()
            
            if model:
                print(f"\n✅ 找到 Model: {model.name}")
                print(f"   当前 model_id: {model.model_id}")
                # Anthropic 格式通常使用 claude 模型名
                # 如果代理支持 kimi，可能需要特殊格式
                # 这里保持 kimi-k2.5，让代理处理
            
            db.commit()
            print("\n✅ 已更新为 anthropic 格式！")
            print(f"   新类型: {provider.provider_type}")
            print(f"   新 URL: {provider.base_url}")
            print("\n请重启后端服务器后再次测试！")
        else:
            print("❌ 未找到 kimi-k2.5 provider")
                
    except Exception as e:
        print(f"❌ 错误: {e}")
        import traceback
        traceback.print_exc()
        db.rollback()
    finally:
        db.close()

if __name__ == "__main__":
    fix_model_format()
