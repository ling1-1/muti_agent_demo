# 前端配置界面和项目管理 - 使用指南

## 📋 新增功能

### 1. 项目管理页面 (ProjectManagement.tsx)
- ✅ 查看所有项目列表
- ✅ 创建新项目
- ✅ 为每个项目配置智能体模型
- ✅ 启动工作流
- ✅ 查看项目详情和进度
- ✅ 实时状态更新

### 2. 模型管理页面 (ModelConfiguration.tsx)
- ✅ 管理LLM提供商（Anthropic、OpenAI、Google、cc-switch）
- ✅ 添加新的LLM提供商
- ✅ 管理LLM模型
- ✅ 添加新模型
- ✅ 查看模型详细信息

### 3. 智能体配置页面 (AgentConfiguration.tsx)
- ✅ 为每个智能体角色选择默认模型
- ✅ 支持4个智能体：Planner、Project Manager、Developer、Tester
- ✅ 实时保存配置
- ✅ 显示模型详细信息

### 4. 统一导航菜单
- ✅ 工作流监控（原Dashboard）
- ✅ 项目管理
- ✅ 智能体配置
- ✅ 模型管理

## 🚀 快速开始

### 1. 安装依赖

```bash
cd src/visualization/frontend
npm install
```

### 2. 启动开发服务器

```bash
npm start
```

前端将在 http://localhost:3000 启动

### 3. 确保后端运行

```bash
cd F:/muti_agent_demo
.venv/Scripts/activate
uvicorn src.api.server:app --reload
```

后端将在 http://localhost:8000 启动

## 📱 界面导航

### 主菜单（顶部导航栏）

1. **工作流监控** 🎯
   - 实时查看工作流执行状态
   - 查看智能体活动
   - 监控任务进度

2. **项目管理** 📁
   - 查看所有项目
   - 创建新项目
   - 配置项目特定的模型
   - 启动和监控工作流

3. **智能体配置** 🤖
   - 为每个智能体选择默认模型
   - 查看当前配置
   - 保存全局默认设置

4. **模型管理** ⚙️
   - 管理LLM提供商
   - 添加和配置模型
   - 查看模型能力

## 💡 使用场景

### 场景1：创建第一个项目

1. 点击顶部菜单 **"项目管理"**
2. 点击 **"创建新项目"** 按钮
3. 填写项目信息：
   - 项目名称：例如 "Simple Calculator"
   - 项目描述：详细描述需求
4. （可选）为每个智能体选择特定模型
5. 点击 **"创建项目"**
6. 项目将自动启动工作流

### 场景2：配置智能体默认模型

1. 点击顶部菜单 **"智能体配置"**
2. 为每个智能体选择模型：
   - **Planner**: 选择擅长规划的模型（如Claude 3.5 Sonnet）
   - **Project Manager**: 选择擅长任务管理的模型（如GPT-4 Turbo）
   - **Developer**: 选择擅长编码的模型（如Claude 3 Haiku）
   - **Tester**: 选择擅长测试的模型（如Gemini 1.5 Flash）
3. 点击 **"保存更改"** 按钮
4. 配置将应用到所有新项目

### 场景3：添加cc-switch提供商

1. 点击顶部菜单 **"模型管理"**
2. 选择 **"LLM 提供商"** 标签
3. 点击 **"添加提供商"** 按钮
4. 填写信息：
   - 提供商名称：CC-Switch
   - 提供商类型：cc-switch
   - Base URL：http://127.0.0.1:15721
   - API Key：（可选）
5. 点击 **"创建"**

### 场景4：添加新模型

1. 点击顶部菜单 **"模型管理"**
2. 选择 **"LLM 模型"** 标签
3. 点击 **"添加模型"** 按钮
4. 填写信息：
   - 模型名称：例如 "Claude 3.5 Sonnet (CC-Switch)"
   - 模型ID：claude-3-5-sonnet-20241022
   - 提供商：选择 CC-Switch
   - 最大Token数：8192
   - 温度：0.7
   - 能力标签：`{"planner": true, "developer": true}`
5. 点击 **"创建"**

### 场景5：查看项目详情

1. 在 **"项目管理"** 页面
2. 点击项目行的 **"查看详情"** 图标（眼睛图标）
3. 查看：
   - 项目基本信息
   - 工作流状态
   - 任务进度
   - 创建的文件
   - Git分支信息

## 🎨 界面特性

### 项目管理页面

**项目列表表格**：
- 项目名称和描述
- 状态标签（Created、Running、Completed、Failed）
- 进度条显示
- 任务完成情况
- 创建时间
- 操作按钮（查看详情、启动工作流）

**创建项目表单**：
- 项目基本信息
- 智能体模型选择（可选，使用默认配置）
- 最大迭代次数
- 自动启动选项

### 智能体配置页面

**智能体卡片**：
- 智能体图标和名称
- 角色描述
- 模型选择下拉框
- 当前模型详细信息
- 保存按钮（仅在有更改时激活）

### 模型管理页面

**提供商表格**：
- 提供商名称和类型
- Base URL
- 激活状态
- 创建时间

**模型表格**：
- 模型名称和ID
- 提供商标签
- 最大Token和温度
- 激活状态
- 能力标签
- 可展开查看详细配置

## 🔧 技术细节

### API集成

所有API调用都在 `src/services/api.ts` 中定义：

```typescript
// 提供商管理
getProviders()
createProvider(provider)
getProvider(id)

// 模型管理
getModels(activeOnly)
createModel(model)
getAvailableModels(agentRole)

// 智能体配置
getAgentModel(agentRole, workflowId)
setAgentModel(agentRole, assignment)
getDefaultAssignments()

// 项目管理
getProjects()
createProject(project)
startWorkflow(workflowId)
getWorkflowStatus(workflowId)
getWorkflowResults(workflowId)
```

### 组件结构

```
src/
├── components/
│   ├── Dashboard.tsx              # 原工作流监控
│   ├── WorkflowVisualizer.tsx     # 工作流可视化
│   ├── ProjectManagement.tsx      # 项目管理（新）
│   ├── AgentConfiguration.tsx     # 智能体配置（新）
│   └── ModelConfiguration.tsx     # 模型管理（新）
├── services/
│   └── api.ts                     # API服务（新）
└── App.tsx                        # 主应用（更新）
```

### 状态管理

- 使用React Hooks（useState、useEffect）
- 本地状态管理
- API调用使用async/await
- 错误处理使用try/catch

## 📊 数据流

```
用户操作 → 前端组件 → API服务 → 后端API → 数据库
                                    ↓
                              工作流执行
                                    ↓
                              WebSocket更新
                                    ↓
                              前端实时更新
```

## 🎯 最佳实践

### 1. 模型选择建议

- **Planner**: 使用最强大的模型（Claude 3.5 Sonnet、GPT-4 Turbo）
- **Project Manager**: 使用平衡的模型（GPT-4 Turbo、Claude 3 Opus）
- **Developer**: 使用快速高效的模型（Claude 3 Haiku、GPT-3.5 Turbo）
- **Tester**: 使用成本效益高的模型（Gemini 1.5 Flash、Claude 3 Haiku）

### 2. 成本优化

- 为不同角色选择合适的模型
- 使用cc-switch在多个提供商间切换
- 监控token使用量
- 根据任务复杂度选择模型

### 3. 性能优化

- 使用更快的模型处理简单任务
- 为复杂任务保留强大模型
- 合理设置最大迭代次数
- 监控工作流执行时间

## 🐛 常见问题

### Q1: 前端无法连接后端

**解决方案**：
1. 确保后端正在运行：`uvicorn src.api.server:app --reload`
2. 检查API_BASE_URL配置：`http://localhost:8000`
3. 检查CORS设置

### Q2: 模型列表为空

**解决方案**：
1. 运行数据库初始化：`.venv/Scripts/python.exe init_db.py`
2. 检查数据库连接
3. 手动添加提供商和模型

### Q3: 创建项目失败

**解决方案**：
1. 检查后端日志
2. 确保至少有一个激活的模型
3. 检查智能体默认配置

### Q4: 工作流无法启动

**解决方案**：
1. 检查智能体模型配置
2. 确保API密钥正确
3. 查看后端错误日志

## 📝 开发说明

### 添加新功能

1. 在 `src/services/api.ts` 添加API方法
2. 创建新组件或更新现有组件
3. 在 `App.tsx` 中添加路由
4. 更新菜单项

### 样式定制

- 使用Ant Design主题配置
- 在 `App.tsx` 中修改 `ConfigProvider` 的 `theme` 属性
- 自定义CSS在 `App.css`

### 调试技巧

1. 打开浏览器开发者工具
2. 查看Network标签监控API调用
3. 查看Console标签查看错误
4. 使用React DevTools查看组件状态

## 🎉 总结

现在你拥有一个**完整的前端管理界面**：

✅ **项目管理**：创建、查看、监控项目
✅ **智能体配置**：为每个角色选择最佳模型
✅ **模型管理**：管理提供商和模型
✅ **实时监控**：查看工作流执行状态

**立即开使用**：
```bash
# 启动后端
uvicorn src.api.server:app --reload

# 启动前端（新终端）
cd src/visualization/frontend
npm start

# 访问
http://localhost:3000
```