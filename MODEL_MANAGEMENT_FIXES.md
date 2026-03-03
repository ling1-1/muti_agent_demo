# 模型管理功能修复说明

## 修复的问题

### 1. init_db.py 不再清空现有数据 ✅

**问题**: 运行 `init_db.py` 会删除所有已配置的模型和Provider

**修复**:
- 修改了 `init_db.py` 中的 `create_sample_data()` 函数
- 现在会先检查数据库中是否已有Provider
- 如果已有数据，会跳过示例数据创建，保留现有配置

**使用方法**:
```bash
# 安全运行，不会删除现有数据
python init_db.py

# 如果确实需要重置数据库，手动删除数据库文件后再运行
rm muti_agent.db  # Linux/Mac
del muti_agent.db  # Windows
python init_db.py
```

---

### 2. 批量导入模型支持选择性导入 ✅

**问题**:
- 批量导入时会导入所有模型，无法选择
- 导入失败时错误信息不清晰

**修复**:
- 添加了预览模式，可以先查看可用模型
- 支持选择性导入指定的模型
- 改进了错误处理和提示

**API使用方法**:

#### 步骤1: 预览可用模型
```bash
# 获取Provider可用的模型列表（不导入）
POST /api/models/providers/{provider_id}/import-models?preview=true

# 响应示例:
{
  "created": 0,
  "skipped": 0,
  "available_models": [
    {
      "id": "gpt-4-turbo",
      "name": "GPT-4 Turbo",
      "owned_by": "openai",
      "created": 1234567890,
      "already_imported": false
    },
    {
      "id": "gpt-3.5-turbo",
      "name": "GPT-3.5 Turbo",
      "owned_by": "openai",
      "created": 1234567890,
      "already_imported": true
    }
  ]
}
```

#### 步骤2: 选择性导入模型
```bash
# 导入选定的模型
POST /api/models/providers/{provider_id}/import-models
Content-Type: application/json

{
  "selected_models": ["gpt-4-turbo", "gpt-4"]
}

# 响应示例:
{
  "created": 2,
  "skipped": 0
}
```

#### 或者: 导入所有模型
```bash
# 不传 selected_models 参数，导入所有模型
POST /api/models/providers/{provider_id}/import-models
Content-Type: application/json

{}

# 或者不传body
POST /api/models/providers/{provider_id}/import-models
```

---

### 3. 模型测试返回JSON而非HTML页面 ✅

**问题**:
- 测试模型时，失败会返回HTML错误页面
- 前端无法正确解析错误信息

**修复**:
- 修改 `/api/models/{model_id}/test` 端点
- 成功和失败都返回JSON格式
- 包含详细的错误信息

**API使用方法**:

```bash
POST /api/models/{model_id}/test
Content-Type: application/json

{
  "prompt": "Hello, how are you?",
  "system": "You are a helpful assistant",
  "max_tokens": 100,
  "temperature": 0.7
}
```

**成功响应**:
```json
{
  "success": true,
  "model_id": 1,
  "model_name": "Claude 3.5 Sonnet",
  "provider_name": "Anthropic",
  "response": "I'm doing well, thank you for asking! How can I help you today?",
  "usage": {
    "input_tokens": 15,
    "output_tokens": 20
  },
  "prompt": "Hello, how are you?"
}
```

**失败响应**:
```json
{
  "success": false,
  "model_id": 1,
  "model_name": "Claude 3.5 Sonnet",
  "provider_name": "Anthropic",
  "error": "Error code: 401 - invalid x-api-key",
  "error_type": "AuthenticationError"
}
```

---

## 前端集成建议

### 批量导入模型的UI流程

```javascript
// 1. 获取可用模型列表
async function previewModels(providerId) {
  const response = await fetch(
    `/api/models/providers/${providerId}/import-models?preview=true`,
    { method: 'POST' }
  );
  const data = await response.json();
  return data.available_models;
}

// 2. 显示模型选择界面
function showModelSelector(models) {
  // 显示复选框列表，让用户选择要导入的模型
  // 已导入的模型可以标记为灰色或禁用
}

// 3. 导入选定的模型
async function importSelectedModels(providerId, selectedModelIds) {
  const response = await fetch(
    `/api/models/providers/${providerId}/import-models`,
    {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ selected_models: selectedModelIds })
    }
  );
  const result = await response.json();
  console.log(`导入成功: ${result.created} 个模型`);
  console.log(`跳过: ${result.skipped} 个模型`);
}
```

### 模型测试的UI处理

```javascript
async function testModel(modelId, prompt) {
  const response = await fetch(`/api/models/${modelId}/test`, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ prompt })
  });

  const result = await response.json();

  if (result.success) {
    // 显示成功结果
    console.log('模型响应:', result.response);
    console.log('Token使用:', result.usage);
  } else {
    // 显示错误信息
    console.error('测试失败:', result.error);
    alert(`模型测试失败: ${result.error}`);
  }
}
```

---

## 测试步骤

### 1. 测试数据保护
```bash
# 1. 添加一些模型到数据库
# 2. 运行 init_db.py
python init_db.py

# 3. 检查数据是否还在
# 应该看到: "Database already has X providers. Skipping sample data creation."
```

### 2. 测试选择性导入
```bash
# 使用curl或Postman测试

# 预览模型
curl -X POST "http://localhost:8000/api/models/providers/1/import-models?preview=true"

# 选择性导入
curl -X POST "http://localhost:8000/api/models/providers/1/import-models" \
  -H "Content-Type: application/json" \
  -d '{"selected_models": ["model-id-1", "model-id-2"]}'
```

### 3. 测试模型测试功能
```bash
curl -X POST "http://localhost:8000/api/models/1/test" \
  -H "Content-Type: application/json" \
  -d '{"prompt": "Hello", "max_tokens": 50}'

# 应该返回JSON，无论成功还是失败
```

---

## 修改的文件

1. **init_db.py** - 添加数据存在检查
2. **src/api/models.py** - 更新以下端点:
   - `POST /api/models/providers/{provider_id}/import-models` - 支持预览和选择性导入
   - `POST /api/models/{model_id}/test` - 返回JSON而非抛出异常

---

## 注意事项

1. **数据库备份**: 虽然现在 `init_db.py` 不会删除数据，但建议在重要操作前备份数据库
2. **API密钥安全**: 确保 `.env` 文件中的API密钥正确配置
3. **错误处理**: 前端应该正确处理 `success: false` 的响应
4. **模型选择**: 批量导入时建议先预览，避免导入不需要的模型

---

## 常见问题

**Q: 如何完全重置数据库？**
A: 删除数据库文件后运行 `python init_db.py`

**Q: 导入模型时出现401错误？**
A: 检查Provider的API密钥是否正确配置

**Q: 预览模式返回空列表？**
A: 检查Provider的base_url是否正确，以及是否支持 `/v1/models` 端点

**Q: 模型测试一直失败？**
A: 查看返回的 `error` 和 `error_type` 字段，通常是API密钥或网络问题
