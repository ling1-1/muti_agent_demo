import React, { useState, useEffect } from 'react';
import {
  Card,
  Table,
  Button,
  Modal,
  Form,
  Input,
  Select,
  Switch,
  message,
  Tabs,
  Tag,
  Space,
  Descriptions,
} from 'antd';
import { PlusOutlined, ApiOutlined, RobotOutlined } from '@ant-design/icons';
import {
  getProviders,
  getModels,
  createProvider,
  createModel,
  updateProvider,
  updateModel,
  getProxyConfig,
  setProxyConfig,
  testProxy,
  importProviderModels,
  testProvider as testProviderApi,
  testModel as testModelApi,
  Provider,
  Model,
  ProxyConfig,
} from '../services/api';

const { TabPane } = Tabs;
const { TextArea } = Input;

const ModelConfiguration: React.FC = () => {
  const [providers, setProviders] = useState<Provider[]>([]);
  const [models, setModels] = useState<Model[]>([]);
  const [loading, setLoading] = useState(false);
  const [providerModalVisible, setProviderModalVisible] = useState(false);
  const [modelModalVisible, setModelModalVisible] = useState(false);
  const [editingModel, setEditingModel] = useState<Model | null>(null);
  const [editingProvider, setEditingProvider] = useState<Provider | null>(null);
  const [testModalVisible, setTestModalVisible] = useState(false);
  const [testLoading, setTestLoading] = useState(false);
  const [testTarget, setTestTarget] = useState<Model | null>(null);
  const [providerTestLoading, setProviderTestLoading] = useState(false);
  const [proxyConfig, setProxyConfigState] = useState<ProxyConfig | null>(null);
  const [proxySaving, setProxySaving] = useState(false);
  const [importModalVisible, setImportModalVisible] = useState(false);
  const [importing, setImporting] = useState(false);
  const [importProviderId, setImportProviderId] = useState<number | null>(null);
  const [providerForm] = Form.useForm();
  const [modelForm] = Form.useForm();
  const [testForm] = Form.useForm();

  useEffect(() => {
    loadData();
  }, []);

  const loadData = async () => {
    setLoading(true);
    try {
      const [providersData, modelsData, proxyData] = await Promise.all([
        getProviders(),
        getModels(false),
        getProxyConfig(),
      ]);
      setProviders(providersData);
      setModels(modelsData);
      setProxyConfigState(proxyData);
    } catch (error: any) {
      message.error(`加载数据失败: ${error.message}`);
    } finally {
      setLoading(false);
    }
  };

  const handleSaveProvider = async (values: any) => {
    try {
      if (editingProvider) {
        await updateProvider(editingProvider.id, values);
        message.success('Provider updated successfully');
      } else {
        await createProvider(values);
        message.success('Provider created successfully');
      }
      setProviderModalVisible(false);
      setEditingProvider(null);
      providerForm.resetFields();
      loadData();
    } catch (error: any) {
      message.error(`Operation failed: ${error.message}`);
    }
  };

  const handleOpenEditProvider = (provider: Provider) => {
    setEditingProvider(provider);
    setProviderModalVisible(true);
    providerForm.setFieldsValue({
      name: provider.name,
      provider_type: provider.provider_type,
      base_url: provider.base_url,
      api_key: provider.api_key,
      is_active: provider.is_active,
      config: provider.config,
    });
  };

  const handleTestProvider = async (provider: Provider) => {
    setProviderTestLoading(true);
    try {
      const result = await testProviderApi(provider.id);
      Modal.info({
        title: 'Provider Test Result',
        width: 720,
        content: (
          <div>
            <p><strong>Provider:</strong> {provider.name}</p>
            <p><strong>URL:</strong> {result.url || '-'}</p>
            <p><strong>Status:</strong> {result.status_code ?? '-'}</p>
            <p><strong>OK:</strong> {String(result.ok)}</p>
            {result.detail && (
              <pre style={{ whiteSpace: 'pre-wrap', marginTop: 12 }}>
                {result.detail}
              </pre>
            )}
          </div>
        ),
      });
    } catch (error: any) {
      message.error(`Provider test failed: ${error.message}`);
    } finally {
      setProviderTestLoading(false);
    }
  };

  const handleProxyChange = (patch: Partial<ProxyConfig>) => {
    setProxyConfigState((prev) => ({
      enabled: prev?.enabled ?? true,
      http_proxy: prev?.http_proxy ?? '',
      https_proxy: prev?.https_proxy ?? '',
      ...patch,
    }));
  };

  const handleSaveProxy = async () => {
    if (!proxyConfig) return;
    setProxySaving(true);
    try {
      const saved = await setProxyConfig({
        enabled: proxyConfig.enabled,
        http_proxy: proxyConfig.http_proxy || null,
        https_proxy: proxyConfig.https_proxy || null,
      });
      setProxyConfigState(saved);
      message.success('Proxy saved');
    } catch (error: any) {
      message.error(`Proxy save failed: ${error.message}`);
    } finally {
      setProxySaving(false);
    }
  };

  const handleTestProxy = async () => {
    setProxySaving(true);
    try {
      const result = await testProxy();
      Modal.info({
        title: 'Proxy Test Result',
        width: 720,
        content: (
          <div>
            <p><strong>URL:</strong> {result.url || '-'}</p>
            <p><strong>Status:</strong> {result.status_code ?? '-'}</p>
            <p><strong>OK:</strong> {String(result.ok)}</p>
            {result.detail && (
              <pre style={{ whiteSpace: 'pre-wrap', marginTop: 12 }}>
                {result.detail}
              </pre>
            )}
          </div>
        ),
      });
    } catch (error: any) {
      message.error(`Proxy test failed: ${error.message}`);
    } finally {
      setProxySaving(false);
    }
  };

  const handleOpenImport = () => {
    setImportProviderId(providers[0]?.id ?? null);
    setImportModalVisible(true);
  };

  const handleImportModels = async () => {
    if (!importProviderId) return;
    setImporting(true);
    try {
      const result = await importProviderModels(importProviderId);
      message.success(`Imported: ${result.created}, skipped: ${result.skipped}`);
      setImportModalVisible(false);
      loadData();
    } catch (error: any) {
      message.error(`Import failed: ${error.message}`);
    } finally {
      setImporting(false);
    }
  };



  const handleSaveModel = async (values: any) => {
    try {
      if (typeof values.capabilities === 'string') {
        try {
          values.capabilities = JSON.parse(values.capabilities);
        } catch {
          values.capabilities = {};
        }
      }
      if (values.capabilities && typeof values.capabilities === 'object' && Object.keys(values.capabilities).length === 0) {
        values.capabilities = null;
      }
      const baseConfig = editingModel?.config || {};
      const useMcp = values.use_mcp ?? baseConfig.use_mcp;
      const mcpModelName = values.mcp_model_name || baseConfig.mcp_model_name;
      const mcpMethod = values.mcp_method || baseConfig.mcp_method;
      values.config = {
        ...baseConfig,
        use_mcp: !!useMcp,
        mcp_model_name: mcpModelName || undefined,
        mcp_method: mcpMethod || undefined,
      };
      delete values.use_mcp;
      delete values.mcp_model_name;
      delete values.mcp_method;
      if (editingModel) {
        await updateModel(editingModel.id, values);
        message.success('Model updated');
      } else {
        await createModel(values);
        message.success('Model created');
      }
      setModelModalVisible(false);
      setEditingModel(null);
      modelForm.resetFields();
      loadData();
    } catch (error: any) {
      message.error(`Save failed: ${error.message}`);
    }
  };

  const handleOpenEditModel = (model: Model) => {
    setEditingModel(model);
    setModelModalVisible(true);
    modelForm.setFieldsValue({
      name: model.name,
      model_id: model.model_id,
      provider_id: model.provider_id,
      description: model.description,
      max_tokens: model.max_tokens,
      temperature: model.temperature,
      context_length: model.context_length,
      cost_per_token: model.cost_per_token,
      capabilities: model.capabilities ? JSON.stringify(model.capabilities, null, 2) : '',
      is_active: model.is_active,
      use_mcp: model.config?.use_mcp ?? false,
      mcp_model_name: model.config?.mcp_model_name || '',
      mcp_method: model.config?.mcp_method || '',
    });
  };

  const handleOpenTest = (model: Model) => {
    setTestTarget(model);
    setTestModalVisible(true);
    testForm.setFieldsValue({
      prompt: 'Reply with OK.',
      system: '',
    });
  };

  const handleRunTest = async (values: any) => {
    if (!testTarget) return;
    setTestLoading(true);
    try {
      const result = await testModelApi(testTarget.id, {
        prompt: values.prompt,
        system: values.system || undefined,
        max_tokens: values.max_tokens ? Number(values.max_tokens) : undefined,
        temperature: values.temperature ? Number(values.temperature) : undefined,
      });
      Modal.info({
        title: 'Model Test Result',
        width: 720,
        content: (
          <div>
            <p><strong>Model:</strong> {result.model_name}</p>
            <p><strong>Provider:</strong> {result.provider_name}</p>
            <pre style={{ whiteSpace: 'pre-wrap', marginTop: 12 }}>
              {result.response || '(empty response)'}
            </pre>
          </div>
        ),
      });
      setTestModalVisible(false);
      testForm.resetFields();
    } catch (error: any) {
      message.error(`Test failed: ${error.message}`);
    } finally {
      setTestLoading(false);
    }
  };

  const providerColumns = [
    {
      title: '名称',
      dataIndex: 'name',
      key: 'name',
      render: (text: string, _record: Provider) => (
        <Space>
          <ApiOutlined />
          <strong>{text}</strong>
        </Space>
      ),
    },
    {
      title: '类型',
      dataIndex: 'provider_type',
      key: 'provider_type',
      render: (type: string) => {
        const colors: Record<string, string> = {
          anthropic: 'blue',
          openai: 'green',
          google: 'orange',
          'cc-switch': 'purple',
        };
        return <Tag color={colors[type] || 'default'}>{type}</Tag>;
      },
    },
    {
      title: 'Base URL',
      dataIndex: 'base_url',
      key: 'base_url',
      ellipsis: true,
    },
    {
      title: '状态',
      dataIndex: 'is_active',
      key: 'is_active',
      render: (active: boolean) => (
        <Tag color={active ? 'success' : 'default'}>
          {active ? '激活' : '未激活'}
        </Tag>
      ),
    },
    {
      title: '创建时间',
      dataIndex: 'created_at',
      key: 'created_at',
      render: (date: string) => new Date(date).toLocaleString('zh-CN'),
    },
    {
      title: 'Actions',
      key: 'actions',
      render: (_: any, record: Provider) => (
        <Space>
          <Button size="small" onClick={() => handleOpenEditProvider(record)}>
            Edit
          </Button>
          <Button size="small" loading={providerTestLoading} onClick={() => handleTestProvider(record)}>
            Test
          </Button>
        </Space>
      ),
    },

  ];

  const modelColumns = [
    {
      title: '模型名称',
      dataIndex: 'name',
      key: 'name',
      render: (text: string, _record: Model) => (
        <Space>
          <RobotOutlined />
          <strong>{text}</strong>
        </Space>
      ),
    },
    {
      title: '模型ID',
      dataIndex: 'model_id',
      key: 'model_id',
      ellipsis: true,
    },
    {
      title: '提供商',
      dataIndex: 'provider_name',
      key: 'provider_name',
      render: (name: string) => <Tag color="blue">{name}</Tag>,
    },
    {
      title: '最大Token',
      dataIndex: 'max_tokens',
      key: 'max_tokens',
    },
    {
      title: '温度',
      dataIndex: 'temperature',
      key: 'temperature',
    },
    {
      title: '状态',
      dataIndex: 'is_active',
      key: 'is_active',
      render: (active: boolean) => (
        <Tag color={active ? 'success' : 'default'}>
          {active ? '激活' : '未激活'}
        </Tag>
      ),
    },
    {
      title: '能力',
      dataIndex: 'capabilities',
      key: 'capabilities',
      render: (capabilities: any) => {
        if (!capabilities) return '-';
        const roles = Object.keys(capabilities).filter((k) => capabilities[k]);
        return (
          <Space size={[0, 4]} wrap>
            {roles.map((role) => (
              <Tag key={role} color="cyan" style={{ fontSize: '11px' }}>
                {role}
              </Tag>
            ))}
          </Space>
        );
      },
    },
    {
      title: 'MCP',
      dataIndex: 'config',
      key: 'mcp',
      render: (config: any) => (
        <Tag color={config?.use_mcp ? 'green' : 'default'}>
          {config?.use_mcp ? 'MCP' : '-'}
        </Tag>
      ),
    },
    {
      title: 'Actions',
      key: 'actions',
      render: (_: any, record: Model) => (
        <Space>
          <Button size="small" onClick={() => handleOpenEditModel(record)}>
            Edit
          </Button>
          <Button size="small" onClick={() => handleOpenTest(record)}>
            Test
          </Button>
        </Space>
      ),
    },

  ];

  return (
    <div>
      <Tabs defaultActiveKey="providers">
        <TabPane tab="LLM 提供商" key="providers">
          <Card
            title="LLM 提供商管理"
            extra={
              <Space>
                <Button
                  type="primary"
                  icon={<PlusOutlined />}
                  onClick={() => { setEditingProvider(null); providerForm.resetFields(); setProviderModalVisible(true); }}
                >
                  添加提供商
                </Button>
                <Button onClick={handleOpenImport}>
                  Import Models
                </Button>
              </Space>
            }
          >

            <div style={{ marginBottom: '12px', padding: '12px', border: '1px solid #f0f0f0', borderRadius: 6 }}>
              <Space wrap>
                <span style={{ fontWeight: 500 }}>Proxy</span>
                <Switch
                  checked={proxyConfig?.enabled ?? true}
                  onChange={(checked) => handleProxyChange({ enabled: checked })}
                />
                <Input
                  style={{ width: 260 }}
                  placeholder="HTTP proxy"
                  value={proxyConfig?.http_proxy ?? ''}
                  onChange={(e) => handleProxyChange({ http_proxy: e.target.value })}
                />
                <Input
                  style={{ width: 260 }}
                  placeholder="HTTPS proxy"
                  value={proxyConfig?.https_proxy ?? ''}
                  onChange={(e) => handleProxyChange({ https_proxy: e.target.value })}
                />
                <Button loading={proxySaving} onClick={handleSaveProxy}>Save</Button>
                <Button loading={proxySaving} onClick={handleTestProxy}>Test</Button>
              </Space>
            </div>
            <Table
              columns={providerColumns}
              dataSource={providers}
              rowKey="id"
              loading={loading}
              pagination={{ pageSize: 10 }}
            />
          </Card>
        </TabPane>

        <TabPane tab="LLM 模型" key="models">
          <Card
            title="LLM 模型管理"
            extra={
              <Button
                type="primary"
                icon={<PlusOutlined />}
                onClick={() => { setEditingModel(null); modelForm.resetFields(); setModelModalVisible(true); }}
              >
                添加模型
              </Button>
            }
          >
            <Table
              columns={modelColumns}
              dataSource={models}
              rowKey="id"
              loading={loading}
              pagination={{ pageSize: 10 }}
              expandable={{
                expandedRowRender: (record) => (
                  <Descriptions bordered size="small" column={2}>
                    <Descriptions.Item label="描述" span={2}>
                      {record.description || '-'}
                    </Descriptions.Item>
                    <Descriptions.Item label="上下文长度">
                      {record.context_length || '-'}
                    </Descriptions.Item>
                    <Descriptions.Item label="成本/Token">
                      {record.cost_per_token || '-'}
                    </Descriptions.Item>
                    <Descriptions.Item label="配置" span={2}>
                      <pre style={{ margin: 0, fontSize: '12px' }}>
                        {JSON.stringify(record.config, null, 2)}
                      </pre>
                    </Descriptions.Item>
                  </Descriptions>
                ),
              }}
            />
          </Card>
        </TabPane>
      </Tabs>

      {/* Provider Modal */}
      <Modal
        title="添加 LLM 提供商"
        open={providerModalVisible}
        onCancel={() => {
          setProviderModalVisible(false);
          setEditingProvider(null);
          providerForm.resetFields();
        }}
        footer={null}
        width={600}
      >
        <Form
          form={providerForm}
          layout="vertical"
          onFinish={handleSaveProvider}
        >
          <Form.Item
            name="name"
            label="提供商名称"
            rules={[{ required: true, message: '请输入提供商名称' }]}
          >
            <Input placeholder="例如: Anthropic, OpenAI, CC-Switch" />
          </Form.Item>

          <Form.Item
            name="provider_type"
            label="提供商类型"
            rules={[{ required: true, message: '请选择提供商类型' }]}
          >
            <Select placeholder="选择类型">
              <Select.Option value="anthropic">Anthropic</Select.Option>
              <Select.Option value="openai">OpenAI</Select.Option>
              <Select.Option value="google">Google</Select.Option>
              <Select.Option value="cc-switch">CC-Switch</Select.Option>
              <Select.Option value="azure">Azure</Select.Option>
              <Select.Option value="local">Local</Select.Option>
            </Select>
          </Form.Item>

          <Form.Item name="base_url" label="Base URL">
            <Input placeholder="例如: https://api.anthropic.com" />
          </Form.Item>

          <Form.Item name="api_key" label="API Key">
            <Input.Password placeholder="输入 API Key（可选）" />
          </Form.Item>

          <Form.Item name="is_active" label="激活" valuePropName="checked" initialValue={true}>
            <Switch />
          </Form.Item>

          <Form.Item>
            <Space>
              <Button type="primary" htmlType="submit">
                创建
              </Button>
              <Button onClick={() => setProviderModalVisible(false)}>
                取消
              </Button>
            </Space>
          </Form.Item>
        </Form>
      </Modal>

      {/* Model Modal */}
      <Modal
        title="添加 LLM 模型"
        open={modelModalVisible}
        onCancel={() => {
          setModelModalVisible(false);
          setEditingModel(null);
          modelForm.resetFields();
        }}
        footer={null}
        width={700}
      >
        <Form form={modelForm} layout="vertical" onFinish={handleSaveModel}>
          <Form.Item
            name="name"
            label="模型名称"
            rules={[{ required: true, message: '请输入模型名称' }]}
          >
            <Input placeholder="例如: Claude 3.5 Sonnet" />
          </Form.Item>

          <Form.Item
            name="model_id"
            label="模型ID"
            rules={[{ required: true, message: '请输入模型ID' }]}
          >
            <Input placeholder="例如: claude-3-5-sonnet-20241022" />
          </Form.Item>

          <Form.Item
            name="provider_id"
            label="提供商"
            rules={[{ required: true, message: '请选择提供商' }]}
          >
            <Select placeholder="选择提供商">
              {providers.map((p) => (
                <Select.Option key={p.id} value={p.id}>
                  {p.name} ({p.provider_type})
                </Select.Option>
              ))}
            </Select>
          </Form.Item>

          <Form.Item name="description" label="描述">
            <TextArea rows={2} placeholder="模型描述" />
          </Form.Item>

          <Form.Item name="max_tokens" label="最大Token数" initialValue={4096}>
            <Input type="number" />
          </Form.Item>

          <Form.Item name="temperature" label="温度" initialValue={0.7}>
            <Input type="number" step="0.1" min="0" max="2" />
          </Form.Item>

          <Form.Item name="context_length" label="上下文长度">
            <Input type="number" placeholder="例如: 200000" />
          </Form.Item>

          <Form.Item name="cost_per_token" label="成本/Token">
            <Input type="number" step="0.000001" placeholder="例如: 0.000003" />
          </Form.Item>

          <Form.Item
            name="capabilities"
            label="能力标签 (JSON)"
            tooltip='例如: {"planner": true, "developer": true}'
          >
            <TextArea
              rows={3}
              placeholder='{"planner": true, "developer": true, "tester": true}'
            />
          </Form.Item>

          <Form.Item name="use_mcp" label="Use MCP" valuePropName="checked" initialValue={false}>
            <Switch />
          </Form.Item>

          <Form.Item name="mcp_model_name" label="MCP Model Name">
            <Input placeholder="nvidia-kimi-2.5 / nvidia-deepseek / nvidia-glm ..." />
          </Form.Item>

          <Form.Item name="mcp_method" label="MCP Method">
            <Input placeholder="chat/completions" />
          </Form.Item>

          <Form.Item name="is_active" label="激活" valuePropName="checked" initialValue={true}>
            <Switch />
          </Form.Item>

          <Form.Item>
            <Space>
              <Button type="primary" htmlType="submit">
                创建
              </Button>
              <Button onClick={() => setModelModalVisible(false)}>
                取消
              </Button>
            </Space>
          </Form.Item>
        </Form>
      </Modal>



      {/* Import Models Modal */}
      <Modal
        title="Import Provider Models"
        open={importModalVisible}
        onCancel={() => setImportModalVisible(false)}
        footer={null}
        width={520}
      >
        <Form layout="vertical" onFinish={handleImportModels}>
          <Form.Item label="Provider" required>
            <Select
              placeholder="Select provider"
              value={importProviderId ?? undefined}
              onChange={(value) => setImportProviderId(value)}
            >
              {providers.map((p) => (
                <Select.Option key={p.id} value={p.id}>
                  {p.name} ({p.provider_type})
                </Select.Option>
              ))}
            </Select>
          </Form.Item>

          <Form.Item>
            <Space>
              <Button type="primary" htmlType="submit" loading={importing} disabled={!importProviderId}>
                Import
              </Button>
              <Button onClick={() => setImportModalVisible(false)}>
                Cancel
              </Button>
            </Space>
          </Form.Item>
        </Form>
      </Modal>
      {/* Test Modal */}
      <Modal
        title="Test Model"
        open={testModalVisible}
        onCancel={() => {
          setTestModalVisible(false);
          testForm.resetFields();
        }}
        footer={null}
        width={700}
      >
        <Form form={testForm} layout="vertical" onFinish={handleRunTest}>
          <Form.Item
            name="prompt"
            label="Prompt"
            rules={[{ required: true, message: 'Please enter a prompt' }]}
          >
            <TextArea rows={4} placeholder="Enter a test prompt" />
          </Form.Item>

          <Form.Item name="system" label="System (optional)">
            <TextArea rows={2} placeholder="Optional system prompt" />
          </Form.Item>

          <Form.Item name="max_tokens" label="Max tokens (optional)">
            <Input type="number" min="1" />
          </Form.Item>

          <Form.Item name="temperature" label="Temperature (optional)">
            <Input type="number" step="0.1" min="0" max="2" />
          </Form.Item>

          <Form.Item>
            <Space>
              <Button type="primary" htmlType="submit" loading={testLoading}>
                Run Test
              </Button>
              <Button onClick={() => setTestModalVisible(false)}>
                Cancel
              </Button>
            </Space>
          </Form.Item>
        </Form>
      </Modal>
    </div>
  );
};

export default ModelConfiguration;
