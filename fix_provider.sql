-- 修复 kimi-k2.5 Provider 配置
-- 使用正确的 API 代理地址

-- 方法1：更新现有的 kimi-k2.5 provider（推荐）
UPDATE llm_providers 
SET 
    base_url = 'https://chat3.sorryios.ai/codex',
    api_key = 'sk-1KPd0ho3f9bF8AzdsxBfcnqDqyX1vLG0',
    provider_type = 'cc-switch',
    updated_at = NOW()
WHERE name = 'kimi-k2.5' 
   OR base_url LIKE '%build.nvidia.com%';

-- 或者方法2：删除错误的 provider，重新创建
-- DELETE FROM llm_providers WHERE name = 'kimi-k2.5';

-- 查看更新后的结果
SELECT id, name, provider_type, base_url, api_key, is_active, created_at, updated_at 
FROM llm_providers 
WHERE name = 'kimi-k2.5';
