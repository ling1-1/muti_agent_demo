# 🎉 多模型集成完成 - 快速开始指南

## ✅ 集成完成确认

所有测试已通过！系统已成功集成以下功能：

### 测试结果
```
[OK] planner: Claude 3.5 Sonnet (Anthropic)
[OK] project_manager: GPT-4 Turbo (OpenAI)
[OK] developer: Claude 3 Haiku (Anthropic)
[OK] tester: Gemini 1.5 Flash (Google)
[OK] Created AnthropicClient
[OK] Created OpenAIClient
[OK] Created GoogleClient
[OK] Created CCSwitchClient
[SUCCESS] All tests passed!
```

## 🚀 立即开始使用

### 1. 启动后端服务

```bash
cd F:/muti_agent_demo
.venv/Scripts/activate
uvicorn src.api.server:app --reload
```

服务将在 http://localhost:8000 启动

### 2. 访问API文档

打开浏览器访问：http://localhost:8000/docs

你将看到所有可用的API端点，包括：
- `/api/models/providers` - 管理LLM提供商
- `/api/models/models` - 管理LLM模型
- `/api/models/agents/{role}/model` - 配置智能体模型
- `/api/projects` - 创建和管理项目

### 3. 启动前端（可选）

```bash
cd src/visualization/frontend
npm install  # 首次运行需要
npm start
```

前端将在 http://localhost:3000 启动

## 📋 当前配置

### 默认模型分配

| 智能体角色 | 模型 | 提供商 |
|-----------|------|--------|
| Planner | Claude 3.5 Sonnet | Anthropic |
| Project Manager | GPT-4 Turbo | OpenAI |
| Developer | Claude 3 Haiku | Anthropic |
| Tester | Gemini 1.5 Flash | Google |

### 数据库信息

- **数据库**: MySQL (`muti_agent_db`)
- **连接**: `mysql+pymysql://root:root@localhost/muti_agent_db`
- **表**: `llm_providers`, `llm_models`, `agent_model_assignments`

## 🔧 配置cc-switch代理

### 方式一：通过API添加cc-switch提供商

```bash
# 1. 添加cc-switch提供商
curl -X POST http://localhost:8000/api/models/providers \
  -H "Content-Type: application/json" \
  -d '{
    "name": "CC-Switch",
    "provider_type": "cc-switch",
    "base_url": "http://127.0.0.1:15721",
    "api_key": "",
    "is_active": true
  }'

# 2. 添加通过cc-switch路由的模型
curl -X POST http://localhost:8000/api/models/models \
  -H "Content-Type: application/json" \
  -d '{
    "name": "Claude 3.5 Sonnet (CC-Switch)",
    "model_id": "claude-3-5-sonnet-20241022",
    "provider_id": 4,
    "description": "Claude via CC-Switch proxy",
    "max_tokens": 8192,
    "temperature": 0.7,
    "capabilities": {
      "planner": true,
      "developer": true,
      "tester": true,
      "project_manager": true
    }
  }'

# 3. 设置智能体使用cc-switch模型
curl -X POST http://localhost:8000/api/models/agents/planner/model \
  -H "Content-Type: application/json" \
  -d '{
    "agent_role": "planner",
    "model_id": 8,
    "is_default": true
  }'
```

### 方式二：直接在数据库中配置

```sql
-- 添加cc-switch提供商
INSERT INTO llm_providers (name, provider_type, base_url, api_key, is_active, created_at, updated_at)
VALUES ('CC-Switch', 'cc-switch', 'http://127.0.0.1:15721', '', 1, NOW(), NOW());

-- 添加模型
INSERT INTO llm_models (name, model_id, provider_id, description, max_tokens, temperature, is_active, created_at, updated_at)
VALUES ('Claude via CC-Switch', 'claude-3-5-sonnet-20241022', 4, 'Claude through CC-Switch', 8192, 0.7, 1, NOW(), NOW());
```

## 📝 使用示例

### 示例1：创建项目（使用默认模型）

```bash
curl -X POST http://localhost:8000/api/projects \
  -H "Content-Type: application/json" \
  -d '{
    "name": "Simple Calculator",
    "description": "Create a calculator with basic arithmetic operations"
  }'
```

### 示例2：创建项目（指定模型）

```bash
curl -X POST http://localhost:8000/api/projects \
  -H "Content-Type: application/json" \
  -d '{
    "name": "Todo App",
    "description": "Create a todo list application",
    "model_config": {
      "planner": 1,
      "project_manager": 4,
      "developer": 3,
      "tester": 7
    }
  }'
```

### 示例3：查看可用模型

```bash
# 列出所有模型
curl http://localhost:8000/api/models/models

# 查看智能体的默认模型分配
curl http://localhost:8000/api/models/agents/defaults
```

### 示例4：更改智能体模型

```bash
# 将Developer改为使用GPT-4
curl -X POST http://localhost:8000/api/models/agents/developer/model \
  -H "Content-Type: application/json" \
  -d '{
    "agent_role": "developer",
    "model_id": 4,
    "is_default": true
  }'
```

## 🔍 验证系统状态

### 运行集成测试

```bash
.venv/Scripts/python.exe test_integration.py
```

### 检查数据库

```bash
mysql -u root -proot -e "USE muti_agent_db; SELECT * FROM llm_providers;"
mysql -u root -proot -e "USE muti_agent_db; SELECT * FROM llm_models;"
mysql -u root -proot -e "USE muti_agent_db; SELECT * FROM agent_model_assignments;"
```

### 测试API端点

```bash
# 健康检查
curl http://localhost:8000/health

# 列出提供商
curl http://localhost:8000/api/models/providers

# 列出模型
curl http://localhost:8000/api/models/models
```

## 🎯 关于cc-switch的说明

### cc-switch是什么？

根据你提供的README_ZH.md，cc-switch是一个**Claude Code / Codex / Gemini CLI全方位辅助工具**，它提供：

1. **统一API代理**：一个入口访问多个LLM提供商
2. **供应商管理**：快速切换不同的API提供商
3. **配置管理**：集中管理API密钥和配置
4. **速度测试**：测试不同提供商的响应速度

### 本项目如何使用cc-switch？

本项目通过**数据库配置**的方式集成cc-switch：

1. **添加cc-switch作为提供商**：在数据库中配置cc-switch的base_url
2. **创建路由模型**：添加通过cc-switch路由的模型
3. **分配给智能体**：将cc-switch模型分配给智能体角色
4. **自动路由**：系统自动通过cc-switch代理调用实际的LLM

### cc-switch配置文件位置

- **数据库**：`~/.cc-switch/cc-switch.db`
- **设置**：`~/.cc-switch/settings.json`
- **Claude配置**：`~/.claude/settings.json`
- **Codex配置**：`~/.codex/auth.json`
- **Gemini配置**：`~/.gemini/.env`

### 如果Claude Code无法使用cc-switch

你提到的问题可能是因为：

1. **Claude Code版本较旧**：不支持自定义base_url
2. **配置未生效**：需要在`~/.claude/settings.json`中配置
3. **cc-switch未运行**：确保cc-switch服务在运行

**解决方案**：本项目通过数据库配置绕过了这个限制！你可以：
- 在数据库中配置cc-switch作为提供商
- 在前端选择使用cc-switch路由的模型
- 系统会自动通过cc-switch代理调用LLM

## 📚 相关文档

- **完整集成说明**：`INTEGRATION_SUMMARY.md`
- **cc-switch文档**：`README_ZH.md`
- **项目README**：`README.md`
- **测试脚本**：`test_integration.py`
- **数据库初始化**：`init_db.py`

## 🐛 故障排除

### 问题1：数据库连接失败

```bash
# 检查MySQL是否运行
mysql -u root -proot -e "SELECT 1;"

# 重新初始化数据库
.venv/Scripts/python.exe init_db.py
```

### 问题2：模型API调用失败

```bash
# 检查API密钥是否正确
# 编辑 .env 文件，确保ANTHROPIC_API_KEY正确

# 或在数据库中更新
mysql -u root -proot -e "USE muti_agent_db; UPDATE llm_providers SET api_key='your-key' WHERE name='Anthropic';"
```

### 问题3：cc-switch连接失败

```bash
# 检查cc-switch是否运行
curl http://127.0.0.1:15721/health

# 检查端口是否正确
# 在数据库中更新base_url
mysql -u root -proot -e "USE muti_agent_db; UPDATE llm_providers SET base_url='http://127.0.0.1:YOUR_PORT' WHERE name='CC-Switch';"
```

## 🎊 总结

你现在拥有一个**完全可配置的多模型智能体协同编码系统**：

✅ **MySQL数据库**：存储所有配置
✅ **多提供商支持**：Anthropic、OpenAI、Google、cc-switch
✅ **统一客户端**：无缝切换不同LLM
✅ **灵活配置**：全局默认 + 工作流级别配置
✅ **REST API**：完整的管理接口
✅ **向后兼容**：自动回退到默认配置

**开始使用**：
```bash
# 1. 启动后端
uvicorn src.api.server:app --reload

# 2. 访问API文档
# http://localhost:8000/docs

# 3. 创建你的第一个项目！
```

祝你使用愉快！🚀