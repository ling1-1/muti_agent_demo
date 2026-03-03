import React, { useState, useEffect } from 'react'
import {
  Card,
  Tag,
  Input,
  Select,
  Space,
  Button,
  Modal,
  Typography,
  Empty,
  Spin,
  message,
  Collapse,
  Badge,
  Tooltip
} from 'antd'
import {
  MessageOutlined,
  SearchOutlined,
  RobotOutlined,
  UserOutlined,
  CodeOutlined,
  FileTextOutlined,
  CheckCircleOutlined,
  ClockCircleOutlined,
  ExpandOutlined,
  CopyOutlined
} from '@ant-design/icons'

const { Text, Title, Paragraph } = Typography
const { Panel } = Collapse

interface Conversation {
  agent: string
  task_id?: string
  trace_id?: string
  summary?: string
  content?: string
  prompt?: string
  system?: string
  response?: string
  status?: string
  timestamp?: string
}

interface Project {
  workflow_id: string
  project_id: string
  name: string
  description?: string
  status: string
  progress?: number
}

const agentColors: Record<string, string> = {
  planner: '#1890ff',
  project_manager: '#722ed1',
  developer: '#52c41a',
  tester: '#faad14',
  system: '#8c8c8c'
}

const agentIcons: Record<string, React.ReactNode> = {
  planner: <FileTextOutlined />,
  project_manager: <UserOutlined />,
  developer: <CodeOutlined />,
  tester: <CheckCircleOutlined />,
  system: <RobotOutlined />
}

const AgentConversations: React.FC = () => {
  const [projects, setProjects] = useState<Project[]>([])
  const [selectedProject, setSelectedProject] = useState<string | null>(null)
  const [conversations, setConversations] = useState<Conversation[]>([])
  const [loading, setLoading] = useState(false)
  const [searchText, setSearchText] = useState('')
  const [agentFilter, setAgentFilter] = useState<string>('all')
  const [selectedConversation, setSelectedConversation] = useState<Conversation | null>(null)
  const [detailModalVisible, setDetailModalVisible] = useState(false)

  // 加载项目列表
  useEffect(() => {
    const fetchProjects = async () => {
      try {
        const response = await fetch('http://localhost:8000/api/projects')
        if (response.ok) {
          const data = await response.json()
          // 后端返回 { projects: [...] } 格式
          const projectList = data.projects || data || []
          console.log('Loaded projects:', projectList)
          setProjects(projectList)
        }
      } catch (error) {
        console.error('Failed to fetch projects:', error)
      }
    }
    fetchProjects()
  }, [])

  // 加载对话数据（初始加载 + 轮询更新）
  useEffect(() => {
    if (!selectedProject) {
      setConversations([])
      return
    }

    const fetchConversations = async () => {
      setLoading(true)
      try {
        const response = await fetch(`http://localhost:8000/api/workflows/${selectedProject}/results`)
        if (response.ok) {
          const data = await response.json()
          console.log('Loaded results:', data)
          const convs = data.agent_conversations || []
          console.log('Conversations:', convs)
          setConversations(convs)
        } else {
          setConversations([])
        }
      } catch (error) {
        console.error('Failed to fetch conversations:', error)
        setConversations([])
      } finally {
        setLoading(false)
      }
    }
    
    // 初始加载
    fetchConversations()
    
    // 每3秒轮询更新（支持实时查看进行中的工作流）
    const interval = setInterval(fetchConversations, 3000)
    return () => clearInterval(interval)
  }, [selectedProject])
  
  // WebSocket 实时更新
  useEffect(() => {
    if (!selectedProject) return
    
    const ws = new WebSocket(`ws://127.0.0.1:8000/ws/${selectedProject}`)
    
    ws.onmessage = (event) => {
      try {
        const data = JSON.parse(event.data)
        console.log('WebSocket message:', data)
        
        // 处理实时对话更新
        if (data.type === 'agent_conversation' && data.conversation) {
          setConversations(prev => {
            // 检查是否已存在（避免重复）
            const exists = prev.some(c => c.trace_id === data.conversation.trace_id)
            if (exists) return prev
            return [...prev, data.conversation]
          })
        }
      } catch (error) {
        console.error('Failed to parse WebSocket message:', error)
      }
    }
    
    ws.onerror = (error) => {
      console.error('WebSocket error:', error)
    }
    
    return () => {
      ws.close()
    }
  }, [selectedProject])

  // 过滤对话
  const filteredConversations = conversations.filter(c => {
    // 智能体过滤
    if (agentFilter !== 'all' && c.agent !== agentFilter) return false
    
    // 搜索过滤
    if (searchText) {
      const searchLower = searchText.toLowerCase()
      const searchFields = [
        c.agent,
        c.task_id,
        c.trace_id,
        c.summary,
        c.content,
        c.prompt,
        c.response,
        c.system
      ].filter(Boolean).join(' ').toLowerCase()
      
      return searchFields.includes(searchLower)
    }
    return true
  })

  // 获取唯一的智能体列表
  const agentOptions = [
    { value: 'all', label: '全部智能体' },
    ...Array.from(new Set(conversations.map(c => c.agent))).map(agent => ({
      value: agent,
      label: (
        <Space>
          {agentIcons[agent] || <RobotOutlined />}
          <span style={{ textTransform: 'capitalize' }}>{agent.replace('_', ' ')}</span>
        </Space>
      )
    }))
  ]

  // 复制到剪贴板
  const copyToClipboard = (text: string) => {
    navigator.clipboard.writeText(text)
    message.success('已复制到剪贴板')
  }

  // 显示对话详情
  const showDetail = (conv: Conversation) => {
    setSelectedConversation(conv)
    setDetailModalVisible(true)
  }

  // 对话卡片组件
  const ConversationCard: React.FC<{ conversation: Conversation }> = ({ conversation }) => {
    const agentColor = agentColors[conversation.agent] || '#8c8c8c'
    const agentIcon = agentIcons[conversation.agent] || <RobotOutlined />

    return (
      <Card
        size="small"
        style={{ marginBottom: 12, borderLeft: `4px solid ${agentColor}` }}
        hoverable
        onClick={() => showDetail(conversation)}
      >
        <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'flex-start' }}>
          <Space>
            <Tag color={agentColor} icon={agentIcon}>
              {conversation.agent?.replace('_', ' ').toUpperCase()}
            </Tag>
            {conversation.task_id && (
              <Text type="secondary" code>{conversation.task_id}</Text>
            )}
            {conversation.trace_id && (
              <Tooltip title={`Trace ID: ${conversation.trace_id}`}>
                <Text type="secondary" style={{ fontSize: 12 }}>
                  <ClockCircleOutlined /> {conversation.trace_id.slice(0, 8)}...
                </Text>
              </Tooltip>
            )}
          </Space>
          <Button
            type="text"
            size="small"
            icon={<ExpandOutlined />}
            onClick={(e) => {
              e.stopPropagation()
              showDetail(conversation)
            }}
          />
        </div>
        
        {conversation.summary && (
          <Paragraph ellipsis={{ rows: 2 }} style={{ marginTop: 8, marginBottom: 0 }}>
            {conversation.summary}
          </Paragraph>
        )}
        
        {conversation.content && (
          <div
            style={{
              marginTop: 8,
              marginBottom: 0,
              padding: 8,
              background: 'rgba(150, 150, 150, 0.1)',
              borderRadius: 4,
              fontSize: 12,
              maxHeight: 80,
              overflow: 'hidden'
            }}
          >
            <Text code style={{ fontSize: 12 }}>
              {conversation.content.length > 200 
                ? conversation.content.slice(0, 200) + '...' 
                : conversation.content}
            </Text>
          </div>
        )}
      </Card>
    )
  }

  // 对话详情模态框
  const DetailModal: React.FC = () => {
    if (!selectedConversation) return null

    const conv = selectedConversation
    const agentColor = agentColors[conv.agent] || '#8c8c8c'
    const agentIcon = agentIcons[conv.agent] || <RobotOutlined />

    return (
      <Modal
        title={
          <Space>
            <Tag color={agentColor} icon={agentIcon}>
              {conv.agent?.replace('_', ' ').toUpperCase()}
            </Tag>
            {conv.task_id && <Text code>{conv.task_id}</Text>}
          </Space>
        }
        open={detailModalVisible}
        onCancel={() => setDetailModalVisible(false)}
        width={900}
        footer={[
          <Button key="close" onClick={() => setDetailModalVisible(false)}>
            关闭
          </Button>
        ]}
      >
        {conv.trace_id && (
          <div style={{ marginBottom: 12 }}>
            <Text type="secondary">Trace ID: </Text>
            <Text code>{conv.trace_id}</Text>
          </div>
        )}

        {conv.summary && (
          <Card size="small" style={{ marginBottom: 12 }}>
            <Text strong>摘要</Text>
            <Paragraph style={{ marginTop: 8, marginBottom: 0 }}>{conv.summary}</Paragraph>
          </Card>
        )}

        <Collapse defaultActiveKey={['response', 'prompt']} style={{ marginBottom: 12 }}>
          {conv.system && (
            <Panel
              header={
                <Space>
                  <RobotOutlined />
                  <Text strong>System Prompt (系统提示词)</Text>
                </Space>
              }
              key="system"
            >
              <div style={{ position: 'relative' }}>
                <Button
                  size="small"
                  icon={<CopyOutlined />}
                  style={{ position: 'absolute', top: 0, right: 0 }}
                  onClick={() => copyToClipboard(conv.system || '')}
                >
                  复制
                </Button>
                <pre style={{
                  whiteSpace: 'pre-wrap',
                  wordBreak: 'break-word',
                  background: 'rgba(150, 150, 150, 0.1)',
                  padding: 12,
                  borderRadius: 4,
                  maxHeight: 300,
                  overflow: 'auto'
                }}>
                  {conv.system}
                </pre>
              </div>
            </Panel>
          )}

          {conv.prompt && (
            <Panel
              header={
                <Space>
                  <UserOutlined />
                  <Text strong>User Prompt (用户提示词)</Text>
                </Space>
              }
              key="prompt"
            >
              <div style={{ position: 'relative' }}>
                <Button
                  size="small"
                  icon={<CopyOutlined />}
                  style={{ position: 'absolute', top: 0, right: 0 }}
                  onClick={() => copyToClipboard(conv.prompt || '')}
                >
                  复制
                </Button>
                <pre style={{
                  whiteSpace: 'pre-wrap',
                  wordBreak: 'break-word',
                  background: 'rgba(150, 150, 150, 0.1)',
                  padding: 12,
                  borderRadius: 4,
                  maxHeight: 300,
                  overflow: 'auto'
                }}>
                  {conv.prompt}
                </pre>
              </div>
            </Panel>
          )}

          {(conv.response || conv.content) && (
            <Panel
              header={
                <Space>
                  <MessageOutlined />
                  <Text strong>Response (模型响应)</Text>
                </Space>
              }
              key="response"
            >
              <div style={{ position: 'relative' }}>
                <Button
                  size="small"
                  icon={<CopyOutlined />}
                  style={{ position: 'absolute', top: 0, right: 0 }}
                  onClick={() => copyToClipboard(conv.response || conv.content || '')}
                >
                  复制
                </Button>
                <pre style={{
                  whiteSpace: 'pre-wrap',
                  wordBreak: 'break-word',
                  background: 'rgba(24, 144, 255, 0.1)',
                  padding: 12,
                  borderRadius: 4,
                  maxHeight: 400,
                  overflow: 'auto'
                }}>
                  {conv.response || conv.content}
                </pre>
              </div>
            </Panel>
          )}
        </Collapse>
      </Modal>
    )
  }

  return (
    <div style={{ padding: 24 }}>
      <Title level={3}>
        <MessageOutlined /> 智能体对话记录
      </Title>
      <Paragraph type="secondary">
        查看各智能体之间的完整对话记录，包括系统提示词、用户提示词和模型响应
      </Paragraph>

      <Card style={{ marginBottom: 16 }}>
        <Space wrap>
          <Select
            placeholder="选择项目"
            style={{ width: 250 }}
            value={selectedProject}
            onChange={setSelectedProject}
            options={projects.map(p => ({
              value: p.workflow_id,
              label: `${p.name} (${p.status})`
            }))}
            allowClear
          />
          
          <Select
            placeholder="筛选智能体"
            style={{ width: 180 }}
            value={agentFilter}
            onChange={setAgentFilter}
            options={agentOptions}
          />

          <Input
            placeholder="搜索对话内容..."
            prefix={<SearchOutlined />}
            style={{ width: 300 }}
            value={searchText}
            onChange={(e) => setSearchText(e.target.value)}
            allowClear
          />

          <Badge count={filteredConversations.length} showZero style={{ backgroundColor: '#52c41a' }}>
            <Tag color="blue">对话数量</Tag>
          </Badge>
        </Space>
      </Card>

      {loading ? (
        <div style={{ textAlign: 'center', padding: 50 }}>
          <Spin size="large" />
        </div>
      ) : !selectedProject ? (
        <Empty
          description="请选择一个项目查看对话记录"
          image={Empty.PRESENTED_IMAGE_SIMPLE}
        />
      ) : filteredConversations.length === 0 ? (
        <Empty
          description="没有找到匹配的对话记录"
          image={Empty.PRESENTED_IMAGE_SIMPLE}
        />
      ) : (
        <div style={{ maxHeight: 'calc(100vh - 300px)', overflow: 'auto' }}>
          {filteredConversations.map((conv, index) => (
            <ConversationCard key={index} conversation={conv} />
          ))}
        </div>
      )}

      <DetailModal />
    </div>
  )
}

export default AgentConversations
