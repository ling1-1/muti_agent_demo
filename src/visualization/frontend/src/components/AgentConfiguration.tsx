import React, { useState, useEffect } from 'react';
import {
  Card,
  Select,
  Button,
  message,
  Descriptions,
  Space,
  Tag,
  Alert,
  Spin,
  Row,
  Col,
  Switch,
  Input,
} from 'antd';
import { SaveOutlined, ReloadOutlined } from '@ant-design/icons';
import {
  getDefaultAssignments,
  getAvailableModels,
  setAgentModel,
  AgentAssignment,
  Model,
} from '../services/api';

const AGENT_ROLES = [
  { key: 'planner', label: 'Planner', description: '分析需求并创建架构计划', icon: '📋' },
  { key: 'project_manager', label: 'Project Manager', description: '分解任务并管理项目', icon: '📊' },
  { key: 'developer', label: 'Developer', description: '实现代码并执行任务', icon: '💻' },
  { key: 'tester', label: 'Tester', description: '测试代码并确保质量', icon: '🧪' },
];

const AgentConfiguration: React.FC = () => {
  const [assignments, setAssignments] = useState<Record<string, AgentAssignment | null>>({});
  const [models, setModels] = useState<Model[]>([]);
  const [loading, setLoading] = useState(false);
  const [saving, setSaving] = useState(false);
  const [selectedModels, setSelectedModels] = useState<Record<string, number>>({});
  const [selectedConfigs, setSelectedConfigs] = useState<Record<string, any>>({});

  useEffect(() => {
    loadData();
  }, []);

  const loadData = async () => {
    setLoading(true);
    try {
      const [assignmentsData, modelsData] = await Promise.all([
        getDefaultAssignments(),
        getAvailableModels(),
      ]);
      setAssignments(assignmentsData);

      // Initialize selected models/configs from current assignments
      const selected: Record<string, number> = {};
      const configs: Record<string, any> = {};
      Object.entries(assignmentsData).forEach(([role, assignment]) => {
        if (assignment) {
          selected[role] = assignment.model_id;
          const assignmentConfig = assignment.config || {};
          if (role === 'planner') {
            configs[role] = {
              ...assignmentConfig,
              use_mcp: false,
              mcp_model_name: null,
              mcp_method: null,
            };
          } else {
            configs[role] = assignmentConfig;
          }
        }
      });
      setSelectedModels(selected);
      setSelectedConfigs(configs);
      setModels(modelsData);
    } catch (error: any) {
      message.error(`加载数据失败: ${error.message}`);
    } finally {
      setLoading(false);
    }
  };

  const normalizeConfig = (config: any) => {
    const normalized = {
      use_mcp: !!config?.use_mcp,
      mcp_model_name: (config?.mcp_model_name || '').trim() || null,
      mcp_method: (config?.mcp_method || '').trim() || null,
    };
    return normalized;
  };

  const handleSaveAssignment = async (agentRole: string) => {
    const modelId = selectedModels[agentRole];
    if (!modelId) {
      message.warning('请先选择一个模型');
      return;
    }

    const normalizedConfig = normalizeConfig(selectedConfigs[agentRole] || {});
    if (agentRole === 'planner') {
      normalizedConfig.use_mcp = false;
      normalizedConfig.mcp_model_name = null;
      normalizedConfig.mcp_method = null;
    }

    setSaving(true);
    try {
      await setAgentModel(agentRole, {
        agent_role: agentRole,
        model_id: modelId,
        is_default: true,
        config: {
          use_mcp: normalizedConfig.use_mcp,
          mcp_model_name: normalizedConfig.use_mcp ? normalizedConfig.mcp_model_name : null,
          mcp_method: normalizedConfig.use_mcp ? normalizedConfig.mcp_method : null,
        },
      });
      message.success(`${agentRole} 的模型配置已保存`);
      loadData();
    } catch (error: any) {
      message.error(`保存失败: ${error.message}`);
    } finally {
      setSaving(false);
    }
  };

  const handleModelChange = (agentRole: string, modelId: number) => {
    setSelectedModels({
      ...selectedModels,
      [agentRole]: modelId,
    });
  };

  const handleConfigChange = (agentRole: string, updates: any) => {
    setSelectedConfigs({
      ...selectedConfigs,
      [agentRole]: {
        ...(selectedConfigs[agentRole] || {}),
        ...updates,
      },
    });
  };

  const getModelInfo = (modelId: number): Model | undefined => {
    return models.find((m) => m.id === modelId);
  };

  const hasChanges = (agentRole: string): boolean => {
    const currentAssignment = assignments[agentRole];
    const selectedModelId = selectedModels[agentRole];
    const currentConfig = normalizeConfig(currentAssignment?.config || {});
    const selectedConfig = normalizeConfig(selectedConfigs[agentRole] || {});
    return (
      currentAssignment?.model_id !== selectedModelId ||
      JSON.stringify(currentConfig) !== JSON.stringify(selectedConfig)
    );
  };

  if (loading) {
    return (
      <div style={{ textAlign: 'center', padding: '50px' }}>
        <Spin size="large" />
        <p style={{ marginTop: '20px' }}>加载配置中...</p>
      </div>
    );
  }

  return (
    <div>
      <Alert
        message="智能体模型配置"
        description="为每个智能体角色选择合适的LLM模型。不同的模型有不同的能力和成本，请根据需求选择。"
        type="info"
        showIcon
        style={{ marginBottom: '24px' }}
      />

      <Row gutter={[16, 16]}>
        {AGENT_ROLES.map((agent) => {
          const assignment = assignments[agent.key];
          const selectedModelId = selectedModels[agent.key];
          const selectedModel = selectedModelId ? getModelInfo(selectedModelId) : null;
          const changed = hasChanges(agent.key);
          let selectedConfig = normalizeConfig(selectedConfigs[agent.key] || {});
          if (agent.key === 'planner') {
            selectedConfig = {
              ...selectedConfig,
              use_mcp: false,
              mcp_model_name: null,
              mcp_method: null,
            };
          }

          return (
            <Col xs={24} lg={12} key={agent.key}>
              <Card
                title={
                  <Space>
                    <span style={{ fontSize: '24px' }}>{agent.icon}</span>
                    <span>{agent.label}</span>
                    {assignment && (
                      <Tag color="green" style={{ marginLeft: '8px' }}>
                        已配置
                      </Tag>
                    )}
                  </Space>
                }
                extra={
                  <Button
                    type={changed ? 'primary' : 'default'}
                    icon={<SaveOutlined />}
                    onClick={() => handleSaveAssignment(agent.key)}
                    loading={saving}
                    disabled={!changed}
                  >
                    {changed ? '保存更改' : '已保存'}
                  </Button>
                }
              >
                <p style={{ color: '#666', marginBottom: '16px' }}>
                  {agent.description}
                </p>

                <div style={{ marginBottom: '16px' }}>
                  <label style={{ display: 'block', marginBottom: '8px', fontWeight: 500 }}>
                    选择模型:
                  </label>
                  <Select
                    style={{ width: '100%' }}
                    placeholder="选择一个模型"
                    value={selectedModelId}
                    onChange={(value) => handleModelChange(agent.key, value)}
                    optionFilterProp="children"
                    showSearch
                  >
                    {models
                      .filter((m) => {
                        // Filter models that have capability for this agent role
                        return !m.capabilities || m.capabilities[agent.key];
                      })
                      .map((model) => (
                        <Select.Option key={model.id} value={model.id}>
                          <Space>
                            <span>{model.name}</span>
                            <Tag color="blue" style={{ fontSize: '11px' }}>
                              {model.provider_name}
                            </Tag>
                          </Space>
                        </Select.Option>
                      ))}
                  </Select>
                </div>

                <div style={{ marginBottom: '16px' }}>
                  <label style={{ display: 'block', marginBottom: '8px', fontWeight: 500 }}>
                    MCP开关:
                  </label>
                  <Space>
                    <Switch
                      checked={selectedConfig.use_mcp}
                      onChange={(checked) => handleConfigChange(agent.key, { use_mcp: checked })}
                      disabled={agent.key === 'planner'}
                    />
                    <span style={{ color: '#666' }}>
                      {agent.key === 'planner' ? 'Planner 不使用 MCP。' : '为该智能体启用 MCP。'}
                    </span>
                  </Space>
                </div>

                {selectedConfig.use_mcp && agent.key !== 'planner' && (
                  <div style={{ marginBottom: '16px' }}>
                    <label style={{ display: 'block', marginBottom: '8px', fontWeight: 500 }}>
                      MCP 模型名称:
                    </label>
                    <Input
                      placeholder="例如: nvidia-kimi-2.5"
                      value={selectedConfig.mcp_model_name || ''}
                      onChange={(e) => handleConfigChange(agent.key, { mcp_model_name: e.target.value })}
                      style={{ marginBottom: '8px' }}
                    />
                    <label style={{ display: 'block', marginBottom: '8px', fontWeight: 500 }}>
                      MCP 方法:
                    </label>
                    <Input
                      placeholder="例如: chat/completions"
                      value={selectedConfig.mcp_method || ''}
                      onChange={(e) => handleConfigChange(agent.key, { mcp_method: e.target.value })}
                    />
                  </div>
                )}

                {selectedModel && (
                  <Descriptions
                    bordered
                    size="small"
                    column={1}
                    style={{ marginTop: '16px' }}
                  >
                    <Descriptions.Item label="模型ID">
                      <code style={{ fontSize: '12px' }}>{selectedModel.model_id}</code>
                    </Descriptions.Item>
                    <Descriptions.Item label="提供商">
                      <Tag color="blue">{selectedModel.provider_name}</Tag>
                    </Descriptions.Item>
                    <Descriptions.Item label="最大Token">
                      {selectedModel.max_tokens}
                    </Descriptions.Item>
                    <Descriptions.Item label="温度">
                      {selectedModel.temperature}
                    </Descriptions.Item>
                    {selectedModel.cost_per_token && (
                      <Descriptions.Item label="成本/Token">
                        ${selectedModel.cost_per_token.toFixed(6)}
                      </Descriptions.Item>
                    )}
                    {selectedModel.description && (
                      <Descriptions.Item label="描述">
                        {selectedModel.description}
                      </Descriptions.Item>
                    )}
                  </Descriptions>
                )}

                {!selectedModel && assignment && (
                  <Alert
                    message="当前配置的模型不可用"
                    description="请选择一个新的模型"
                    type="warning"
                    showIcon
                    style={{ marginTop: '16px' }}
                  />
                )}
              </Card>
            </Col>
          );
        })}
      </Row>

      <div style={{ marginTop: '24px', textAlign: 'center' }}>
        <Button icon={<ReloadOutlined />} onClick={loadData}>
          刷新配置
        </Button>
      </div>
    </div>
  );
};

export default AgentConfiguration;
