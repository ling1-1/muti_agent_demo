import React, { useState, useEffect } from 'react';
import {
  Card,
  Table,
  Button,
  Modal,
  Form,
  Input,
  Select,
  message,
  Tag,
  Space,
  Progress,
  Descriptions,
  Tooltip,
  Empty,
  Switch,
} from 'antd';
import {
  PlusOutlined,
  PlayCircleOutlined,
  EyeOutlined,
  FolderOutlined,
  ClockCircleOutlined,
  CheckCircleOutlined,
  CloseCircleOutlined,
  SyncOutlined,
  PauseCircleOutlined,
  RedoOutlined,
  DeleteOutlined,
  ExclamationCircleOutlined,
} from '@ant-design/icons';
import {
  getProjects,
  createProject,
  startWorkflow,
  pauseWorkflow,
  resumeWorkflow,
  restartWorkflow,
  deleteProject,
  getWorkflowStatus,
  getWorkflowResults,
  getAvailableModels,
  resolveConflict,
  Model,
  pickProjectDirectory,
} from '../services/api';

const { TextArea } = Input;

interface Project {
  project_id: string;
  workflow_id: string;
  name: string;
  description: string;
  status: string;
  created_at: string;
  progress?: number;
  tasks_completed?: number;
  total_tasks?: number;
  config?: Record<string, any>;
}

const ProjectManagement: React.FC = () => {
  const [projects, setProjects] = useState<Project[]>([]);
  const [models, setModels] = useState<Model[]>([]);
  const [loading, setLoading] = useState(false);
  const [createModalVisible, setCreateModalVisible] = useState(false);
  const [detailModalVisible, setDetailModalVisible] = useState(false);
  const [selectedProject, setSelectedProject] = useState<Project | null>(null);
  const [workflowDetails, setWorkflowDetails] = useState<any>(null);
  const [resolvingConflict, setResolvingConflict] = useState(false);
  const [form] = Form.useForm();

  useEffect(() => {
    loadProjects();
    loadModels();
  }, []);

  const loadProjects = async () => {
    setLoading(true);
    try {
      const data = await getProjects();
      setProjects(data);
    } catch (error: any) {
      message.error(`加载项目失败: ${error.message}`);
    } finally {
      setLoading(false);
    }
  };

  const loadModels = async () => {
    try {
      const data = await getAvailableModels();
      setModels(data);
    } catch (error: any) {
      console.error('Failed to load models:', error);
    }
  };

  const handleCreateProject = async (values: any) => {
    try {
      const projectData: any = {
        name: values.name,
        description: values.description,
        config: {
          max_iterations: values.max_iterations || 10,
          auto_commit: values.auto_commit !== false,
          project_dir: values.project_dir || null,
          allow_file_ops: values.allow_file_ops !== false,
        },
      };

      // Add agent settings if specified
      if (values.planner_model || values.pm_model || values.dev_model || values.tester_model) {
        projectData.agent_settings = {};
        if (values.planner_model) projectData.agent_settings.planner = values.planner_model;
        if (values.pm_model) projectData.agent_settings.project_manager = values.pm_model;
        if (values.dev_model) projectData.agent_settings.developer = values.dev_model;
        if (values.tester_model) projectData.agent_settings.tester = values.tester_model;
      }

      const project = await createProject(projectData);
      message.success('项目创建成功');

      // Auto-start workflow if requested
      if (values.auto_start) {
        await startWorkflow(project.workflow_id);
        message.info('工作流已启动');
      }

      setCreateModalVisible(false);
      form.resetFields();
      loadProjects();
    } catch (error: any) {
      message.error(`创建项目失败: ${error.message}`);
    }
  };

  const handlePickDirectory = async () => {
    try {
      const result = await pickProjectDirectory();
      form.setFieldsValue({ project_dir: result.path });
      message.success('已选择项目目录');
    } catch (error: any) {
      message.error(`选择目录失败: ${error.message}`);
    }
  };

  const handleStartWorkflow = async (workflowId: string) => {
    try {
      await startWorkflow(workflowId);
      message.success('工作流已启动');
      loadProjects();
    } catch (error: any) {
      message.error(`启动失败: ${error.message}`);
    }
  };

  const handlePauseWorkflow = async (workflowId: string) => {
    try {
      await pauseWorkflow(workflowId);
      message.success('工作流已暂停');
      loadProjects();
    } catch (error: any) {
      message.error(`暂停失败: ${error.message}`);
    }
  };

  const handleResumeWorkflow = async (workflowId: string) => {
    try {
      await resumeWorkflow(workflowId);
      message.success('工作流已恢复');
      loadProjects();
    } catch (error: any) {
      message.error(`恢复失败: ${error.message}`);
    }
  };

  const handleRestartWorkflow = async (workflowId: string) => {
    try {
      await restartWorkflow(workflowId);
      message.success('工作流已重启');
      loadProjects();
    } catch (error: any) {
      message.error(`重启失败: ${error.message}`);
    }
  };

  const handleDeleteProject = async (project: Project) => {
    Modal.confirm({
      title: '确认删除项目',
      icon: <ExclamationCircleOutlined />,
      content: `确定要删除项目 "${project.name}" 吗？此操作不可恢复。`,
      okText: '删除',
      okType: 'danger',
      cancelText: '取消',
      onOk: async () => {
        try {
          await deleteProject(project.workflow_id);
          message.success('项目已删除');
          loadProjects();
        } catch (error: any) {
          message.error(`删除失败: ${error.message}`);
        }
      },
    });
  };

  const handleViewDetails = async (project: Project) => {
    setSelectedProject(project);
    setDetailModalVisible(true);
    try {
      const [status, results] = await Promise.all([
        getWorkflowStatus(project.workflow_id).catch(() => null),
        getWorkflowResults(project.workflow_id).catch(() => null),
      ]);
      setWorkflowDetails({ status, results });
    } catch (error: any) {
      console.error('Failed to load workflow details:', error);
    }
  };

  const refreshWorkflowDetails = async () => {
    if (!selectedProject) return;
    const [status, results] = await Promise.all([
      getWorkflowStatus(selectedProject.workflow_id).catch(() => null),
      getWorkflowResults(selectedProject.workflow_id).catch(() => null),
    ]);
    setWorkflowDetails({ status, results });
  };

  const handleResolveConflict = async (taskId: string, selectedIndex: number) => {
    if (!selectedProject) return;
    setResolvingConflict(true);
    try {
      await resolveConflict(selectedProject.workflow_id, {
        task_id: taskId,
        selected_index: selectedIndex,
      });
      message.success('已选择候选结果');
      await refreshWorkflowDetails();
      loadProjects();
    } catch (error: any) {
      message.error(`解决冲突失败: ${error.message}`);
    } finally {
      setResolvingConflict(false);
    }
  };

  const formatCandidatePreview = (candidate: any) => {
    const text =
      candidate?.explanation ||
      candidate?.task_description ||
      candidate?.summary ||
      candidate?.generated_code?.response_text ||
      '';
    if (text) return text;
    try {
      return JSON.stringify(candidate?.generated_code || candidate, null, 2);
    } catch {
      return '';
    }
  };

  const getStatusIcon = (status: string) => {
    switch (status) {
      case 'completed':
        return <CheckCircleOutlined style={{ color: '#52c41a' }} />;
      case 'running':
      case 'starting':
        return <SyncOutlined spin style={{ color: '#1890ff' }} />;
      case 'blocked':
        return <ClockCircleOutlined style={{ color: '#faad14' }} />;
      case 'failed':
        return <CloseCircleOutlined style={{ color: '#ff4d4f' }} />;
      default:
        return <ClockCircleOutlined style={{ color: '#faad14' }} />;
    }
  };

  const getStatusColor = (status: string) => {
    switch (status) {
      case 'completed':
        return 'success';
      case 'running':
      case 'starting':
        return 'processing';
      case 'blocked':
        return 'warning';
      case 'failed':
        return 'error';
      default:
        return 'default';
    }
  };

  const columns = [
    {
      title: '项目名称',
      dataIndex: 'name',
      key: 'name',
      render: (text: string) => (
        <Space>
          <FolderOutlined />
          <strong>{text}</strong>
        </Space>
      ),
    },
    {
      title: '描述',
      dataIndex: 'description',
      key: 'description',
      ellipsis: true,
    },
    {
      title: '状态',
      dataIndex: 'status',
      key: 'status',
      render: (status: string) => (
        <Tag icon={getStatusIcon(status)} color={getStatusColor(status)}>
          {status.toUpperCase()}
        </Tag>
      ),
    },
    {
      title: '进度',
      key: 'progress',
      render: (_: any, record: Project) => {
        const progress = record.progress || 0;
        const tasksCompleted = record.tasks_completed || 0;
        const totalTasks = record.total_tasks || 0;

        return (
          <div style={{ width: '150px' }}>
            <Progress
              percent={Math.round(progress)}
              size="small"
              status={record.status === 'failed' ? 'exception' : undefined}
            />
            {totalTasks > 0 && (
              <div style={{ fontSize: '12px', color: '#666', marginTop: '4px' }}>
                {tasksCompleted} / {totalTasks} 任务
              </div>
            )}
          </div>
        );
      },
    },
    {
      title: '创建时间',
      dataIndex: 'created_at',
      key: 'created_at',
      render: (date: string) => new Date(date).toLocaleString('zh-CN'),
    },
    {
      title: '操作',
      key: 'actions',
      width: 280,
      render: (_: any, record: Project) => (
        <Space>
          <Tooltip title="查看详情">
            <Button
              type="link"
              icon={<EyeOutlined />}
              onClick={() => handleViewDetails(record)}
            />
          </Tooltip>

          {/* 启动按钮 - 仅 created 状态 */}
          {record.status === 'created' && (
            <Tooltip title="启动工作流">
              <Button
                type="link"
                icon={<PlayCircleOutlined />}
                onClick={() => handleStartWorkflow(record.workflow_id)}
              />
            </Tooltip>
          )}

          {/* 暂停/恢复按钮 - running 状态 */}
          {(record.status === 'running' || record.status === 'starting') && (
            <Tooltip title="暂停工作流">
              <Button
                type="link"
                icon={<PauseCircleOutlined />}
                onClick={() => handlePauseWorkflow(record.workflow_id)}
              />
            </Tooltip>
          )}
          {record.status === 'paused' && (
            <Tooltip title="恢复工作流">
              <Button
                type="link"
                icon={<PlayCircleOutlined />}
                onClick={() => handleResumeWorkflow(record.workflow_id)}
              />
            </Tooltip>
          )}

          {/* 重启按钮 - completed/failed 状态 */}
          {(record.status === 'completed' || record.status === 'failed' || record.status === 'cancelled') && (
            <Tooltip title="重新运行">
              <Button
                type="link"
                icon={<RedoOutlined />}
                onClick={() => handleRestartWorkflow(record.workflow_id)}
              />
            </Tooltip>
          )}

          {/* 删除按钮 */}
          <Tooltip title="删除项目">
            <Button
              type="link"
              danger
              icon={<DeleteOutlined />}
              onClick={() => handleDeleteProject(record)}
            />
          </Tooltip>
        </Space>
      ),
    },
  ];

  return (
    <div>
      <Card
        title={
          <Space>
            <FolderOutlined />
            <span>项目管理</span>
          </Space>
        }
        extra={
          <Button
            type="primary"
            icon={<PlusOutlined />}
            onClick={() => setCreateModalVisible(true)}
          >
            创建新项目
          </Button>
        }
      >
        <Table
          columns={columns}
          dataSource={projects}
          rowKey="project_id"
          loading={loading}
          pagination={{ pageSize: 10 }}
          locale={{
            emptyText: (
              <Empty
                description="暂无项目"
                image={Empty.PRESENTED_IMAGE_SIMPLE}
              >
                <Button
                  type="primary"
                  icon={<PlusOutlined />}
                  onClick={() => setCreateModalVisible(true)}
                >
                  创建第一个项目
                </Button>
              </Empty>
            ),
          }}
        />
      </Card>

      {/* Create Project Modal */}
      <Modal
        title="创建新项目"
        open={createModalVisible}
        onCancel={() => {
          setCreateModalVisible(false);
          form.resetFields();
        }}
        footer={null}
        width={700}
      >
        <Form form={form} layout="vertical" onFinish={handleCreateProject}>
          <Form.Item
            name="name"
            label="项目名称"
            rules={[{ required: true, message: '请输入项目名称' }]}
          >
            <Input placeholder="例如: Simple Calculator" />
          </Form.Item>

          <Form.Item
            name="description"
            label="项目描述"
            rules={[{ required: true, message: '请输入项目描述' }]}
          >
            <TextArea
              rows={4}
              placeholder="详细描述项目需求，例如: 创建一个支持加减乘除的计算器应用..."
            />
          </Form.Item>

          <Form.Item name="project_dir" label="项目目录">
            <Space style={{ width: '100%' }}>
              <Input readOnly placeholder="请选择项目目录" />
              <Button onClick={handlePickDirectory}>选择目录</Button>
            </Space>
          </Form.Item>

          <Form.Item name="allow_file_ops" valuePropName="checked" initialValue={true}>
            <Space>
              <Switch />
              <span>允许智能体在该目录下操作文件</span>
            </Space>
          </Form.Item>

          <Form.Item label="智能体模型配置（可选）">
            <Space direction="vertical" style={{ width: '100%' }}>
              <Form.Item name="planner_model" label="Planner 模型" style={{ marginBottom: 8 }}>
                <Select placeholder="使用默认配置" allowClear>
                  {models
                    .filter((m) => !m.capabilities || m.capabilities.planner)
                    .map((m) => (
                      <Select.Option key={m.id} value={m.id}>
                        {m.name} ({m.provider_name})
                      </Select.Option>
                    ))}
                </Select>
              </Form.Item>

              <Form.Item name="pm_model" label="Project Manager 模型" style={{ marginBottom: 8 }}>
                <Select placeholder="使用默认配置" allowClear>
                  {models
                    .filter((m) => !m.capabilities || m.capabilities.project_manager)
                    .map((m) => (
                      <Select.Option key={m.id} value={m.id}>
                        {m.name} ({m.provider_name})
                      </Select.Option>
                    ))}
                </Select>
              </Form.Item>

              <Form.Item name="dev_model" label="Developer 模型" style={{ marginBottom: 8 }}>
                <Select placeholder="使用默认配置" allowClear>
                  {models
                    .filter((m) => !m.capabilities || m.capabilities.developer)
                    .map((m) => (
                      <Select.Option key={m.id} value={m.id}>
                        {m.name} ({m.provider_name})
                      </Select.Option>
                    ))}
                </Select>
              </Form.Item>

              <Form.Item name="tester_model" label="Tester 模型" style={{ marginBottom: 8 }}>
                <Select placeholder="使用默认配置" allowClear>
                  {models
                    .filter((m) => !m.capabilities || m.capabilities.tester)
                    .map((m) => (
                      <Select.Option key={m.id} value={m.id}>
                        {m.name} ({m.provider_name})
                      </Select.Option>
                    ))}
                </Select>
              </Form.Item>
            </Space>
          </Form.Item>

          <Form.Item name="max_iterations" label="最大迭代次数" initialValue={10}>
            <Input type="number" min={1} max={50} />
          </Form.Item>

          <Form.Item name="auto_start" valuePropName="checked" initialValue={true}>
            <Space>
              <input type="checkbox" />
              <span>创建后自动启动工作流</span>
            </Space>
          </Form.Item>

          <Form.Item>
            <Space>
              <Button type="primary" htmlType="submit">
                创建项目
              </Button>
              <Button onClick={() => setCreateModalVisible(false)}>
                取消
              </Button>
            </Space>
          </Form.Item>
        </Form>
      </Modal>

      {/* Project Details Modal */}
      <Modal
        title={`项目详情: ${selectedProject?.name}`}
        open={detailModalVisible}
        onCancel={() => {
          setDetailModalVisible(false);
          setSelectedProject(null);
          setWorkflowDetails(null);
        }}
        footer={
          selectedProject && (
            <Space>
              {/* 根据状态显示不同操作 */}
              {selectedProject.status === 'created' && (
                <Button
                  type="primary"
                  icon={<PlayCircleOutlined />}
                  onClick={() => {
                    handleStartWorkflow(selectedProject.workflow_id);
                    setDetailModalVisible(false);
                  }}
                >
                  启动工作流
                </Button>
              )}

              {(selectedProject.status === 'running' || selectedProject.status === 'starting') && (
                <Button
                  icon={<PauseCircleOutlined />}
                  onClick={() => {
                    handlePauseWorkflow(selectedProject.workflow_id);
                    refreshWorkflowDetails();
                  }}
                >
                  暂停
                </Button>
              )}

              {selectedProject.status === 'paused' && (
                <Button
                  type="primary"
                  icon={<PlayCircleOutlined />}
                  onClick={() => {
                    handleResumeWorkflow(selectedProject.workflow_id);
                    refreshWorkflowDetails();
                  }}
                >
                  恢复
                </Button>
              )}

              {(selectedProject.status === 'completed' || selectedProject.status === 'failed' || selectedProject.status === 'cancelled') && (
                <Button
                  type="primary"
                  icon={<RedoOutlined />}
                  onClick={() => {
                    handleRestartWorkflow(selectedProject.workflow_id);
                    setDetailModalVisible(false);
                  }}
                >
                  重新运行
                </Button>
              )}

              <Button
                danger
                icon={<DeleteOutlined />}
                onClick={() => {
                  handleDeleteProject(selectedProject);
                  setDetailModalVisible(false);
                }}
              >
                删除项目
              </Button>

              <Button onClick={() => setDetailModalVisible(false)}>
                关闭
              </Button>
            </Space>
          )
        }
        width={800}
      >
        {selectedProject && (
          <div>
            <Descriptions bordered column={2}>
              <Descriptions.Item label="项目ID" span={2}>
                <code>{selectedProject.project_id}</code>
              </Descriptions.Item>
              <Descriptions.Item label="工作流ID" span={2}>
                <code>{selectedProject.workflow_id}</code>
              </Descriptions.Item>
              <Descriptions.Item label="状态">
                <Tag icon={getStatusIcon(selectedProject.status)} color={getStatusColor(selectedProject.status)}>
                  {selectedProject.status.toUpperCase()}
                </Tag>
              </Descriptions.Item>
              <Descriptions.Item label="创建时间">
                {new Date(selectedProject.created_at).toLocaleString('zh-CN')}
              </Descriptions.Item>
              <Descriptions.Item label="描述" span={2}>
                {selectedProject.description}
              </Descriptions.Item>
            </Descriptions>

            {workflowDetails?.status && (
              <div style={{ marginTop: '24px' }}>
                <h4>工作流状态</h4>
                <Descriptions bordered column={2} size="small">
                  <Descriptions.Item label="当前智能体">
                    {workflowDetails.status.current_agent || '-'}
                  </Descriptions.Item>
                  <Descriptions.Item label="进度">
                    {Math.round(workflowDetails.status.progress || 0)}%
                  </Descriptions.Item>
                  <Descriptions.Item label="已完成任务">
                    {workflowDetails.status.tasks_completed || 0}
                  </Descriptions.Item>
                  <Descriptions.Item label="总任务数">
                    {workflowDetails.status.total_tasks || 0}
                  </Descriptions.Item>
                </Descriptions>
              </div>
            )}

            {workflowDetails?.results && (
              <div style={{ marginTop: '24px' }}>
                <h4>工作流结果</h4>
                <Descriptions bordered column={1} size="small">
                  <Descriptions.Item label="成功率">
                    {(workflowDetails.results.success_rate * 100).toFixed(1)}%
                  </Descriptions.Item>
                  <Descriptions.Item label="创建的文件">
                    {workflowDetails.results.files_created?.length || 0} 个文件
                  </Descriptions.Item>
                  {workflowDetails.results.git_branch && (
                    <Descriptions.Item label="Git 分支">
                      {workflowDetails.results.git_branch}
                    </Descriptions.Item>
                  )}
                </Descriptions>
              </div>
            )}

            {workflowDetails?.results?.conflicts?.length > 0 && (
              <div style={{ marginTop: '24px' }}>
                <h4>冲突裁决</h4>
                {workflowDetails.results.conflicts
                  .filter((c: any) => !c.resolved)
                  .map((conflict: any) => (
                    <Card
                      key={`${conflict.task_id}-${conflict.reason}`}
                      size="small"
                      style={{ marginBottom: '12px' }}
                    >
                      <Space direction="vertical" style={{ width: '100%' }}>
                        <div>
                          <strong>任务:</strong> {conflict.task_id}
                        </div>
                        <div>
                          <strong>原因:</strong> {conflict.reason || '-'}
                        </div>
                        {(conflict.candidates || []).map((candidate: any, index: number) => (
                          <Card
                            key={`${conflict.task_id}-${index}`}
                            type="inner"
                            size="small"
                            title={`候选 ${index + 1}`}
                            extra={
                              <Button
                                size="small"
                                type="primary"
                                loading={resolvingConflict}
                                onClick={() => handleResolveConflict(conflict.task_id, index)}
                              >
                                选择
                              </Button>
                            }
                          >
                            <div style={{ whiteSpace: 'pre-wrap' }}>
                              {formatCandidatePreview(candidate)}
                            </div>
                          </Card>
                        ))}
                      </Space>
                    </Card>
                  ))}
              </div>
            )}
          </div>
        )}
      </Modal>
    </div>
  );
};

export default ProjectManagement;
