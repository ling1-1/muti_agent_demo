import React, { useState, useEffect } from 'react'
import { Card, Row, Col, Statistic, Progress, Table, Tag, Button, Modal, Form, Input, Alert, message, Select, Space, Radio } from 'antd'
import { PlayCircleOutlined, PauseCircleOutlined, ReloadOutlined, FileTextOutlined, CodeOutlined, CheckCircleOutlined, ExclamationCircleOutlined } from '@ant-design/icons'
import type { RadioChangeEvent } from 'antd'
import { Line } from '@ant-design/charts'
import { useWorkflowStore } from '../stores/workflowStore'
import { getProjects, getWorkflowStatus, getWorkflowResults, pauseWorkflow, resumeWorkflow, restartWorkflow } from '../services/api'

const { TextArea } = Input

const Dashboard: React.FC = () => {
  const [ws, setWs] = useState<WebSocket | null>(null)
  const [isModalVisible, setIsModalVisible] = useState(false)
  const [form] = Form.useForm()
  const [loading, setLoading] = useState(false)
  const { workflows, activeWorkflow, addWorkflow, setWorkflows, updateWorkflow, setActiveWorkflow } = useWorkflowStore()
  const [activeDetails, setActiveDetails] = useState<any>(null)
  const [logs, setLogs] = useState<Array<{ timestamp: string; level?: string; agent?: string; trace_id?: string; task_id?: string; file_path?: string; exit_code?: number; command?: string; event?: string; message: string }>>([])
  const [logLevelFilter, setLogLevelFilter] = useState<string>('all')
  const [logAgentFilter, setLogAgentFilter] = useState<string>('all')
  const [logTraceFilter, setLogTraceFilter] = useState<string>('')
  const [conversationSearch, setConversationSearch] = useState<string>('')

  // Load workflows from backend
  useEffect(() => {
    const loadFromApi = async () => {
      try {
        const projects = await getProjects()
        const mapped = projects.map((p: any) => ({
          id: p.workflow_id,
          project_id: p.project_id,
          name: p.name,
          description: p.description,
          status: p.status,
          progress: p.progress || 0,
          tasks_completed: p.tasks_completed || 0,
          total_tasks: p.total_tasks || 0,
          created_at: p.created_at,
          agents: []
        }))
        setWorkflows(mapped)
      } catch (error) {
        console.error('Failed to load projects:', error)
      }
    }
    loadFromApi()
  }, [])

  // Poll workflow status
  useEffect(() => {
    if (workflows.length === 0) return
    const interval = setInterval(async () => {
      await Promise.all(
        workflows.map(async (w) => {
          try {
            const status = await getWorkflowStatus(w.id)
            updateWorkflow(w.id, {
              status: status.status,
              progress: status.progress || 0,
              tasks_completed: status.tasks_completed || 0,
              total_tasks: status.total_tasks || 0,
              current_agent: status.current_agent || null
            })
          } catch (error) {
            console.error('Failed to refresh workflow status:', error)
          }
        })
      )
    }, 5000)
    return () => clearInterval(interval)
  }, [workflows.length])

  // Load active workflow details
  useEffect(() => {
    const loadDetails = async () => {
      if (!activeWorkflow) {
        setActiveDetails(null)
        return
      }
      try {
        const [status, results] = await Promise.all([
          getWorkflowStatus(activeWorkflow.id).catch(() => null),
          getWorkflowResults(activeWorkflow.id).catch(() => null)
        ])
        setActiveDetails({ status, results })
        if (results) {
          updateWorkflow(activeWorkflow.id, {
            files_created: results.files_created || [],
            git_branch: results.git_branch
          })
        }
        if (results?.event_log) {
          const normalized = results.event_log.map((e: any) => {
            let agent = 'system'
            if (typeof e.event === 'string' && e.event.includes('_')) {
              agent = e.event.startsWith('project_manager_') ? 'project_manager' : e.event.split('_')[0]
            }
            return {
              timestamp: e.timestamp,
              level: e.level,
              agent,
              trace_id: e.data?.trace_id,
              task_id: e.data?.task_id,
              file_path: e.data?.file_path,
              exit_code: e.data?.exit_code,
              command: e.data?.command,
              event: e.event,
              message: `${e.event}${e.data ? ` | ${JSON.stringify(e.data)}` : ''}`
            }
          })
          setLogs(normalized.slice(-200))
        }
      } catch (error) {
        console.error('Failed to load workflow details:', error)
      }
    }
    loadDetails()
  }, [activeWorkflow?.id])

  // Initialize WebSocket connection
  useEffect(() => {
    let reconnectInterval: NodeJS.Timeout

    const connectWebSocket = () => {
      // 使用原生 WebSocket 连接 FastAPI WebSocket 端点
      const workflowId = activeWorkflow?.id || 'default'
      const newWs = new WebSocket(`ws://127.0.0.1:8000/ws/${workflowId}`)

      newWs.onopen = () => {
        console.log('Connected to WebSocket server')
      }

      newWs.onmessage = (event) => {
        try {
          const data = JSON.parse(event.data)
          console.log('WebSocket message:', data)

          if (data.type === 'state_update' && data.workflow_id) {
            updateWorkflow(data.workflow_id, data.state)
            // 检查是否为 blocked 状态
            if (data.state?.status === 'blocked' || data.state?.workflow_status === 'blocked') {
              message.warning('工作流被阻塞，需要手动裁决')
            }
            if (data.state?.event_log) {
              const normalized = data.state.event_log.map((e: any) => {
                let agent = 'system'
                if (typeof e.event === 'string' && e.event.includes('_')) {
                  agent = e.event.startsWith('project_manager_') ? 'project_manager' : e.event.split('_')[0]
                }
                return {
                  timestamp: e.timestamp,
                  level: e.level,
                  agent,
                  trace_id: e.data?.trace_id,
                  task_id: e.data?.task_id,
                  file_path: e.data?.file_path,
                  exit_code: e.data?.exit_code,
                  command: e.data?.command,
                  event: e.event,
                  message: `${e.event}${e.data ? ` | ${JSON.stringify(e.data)}` : ''}`
                }
              })
              setLogs(normalized.slice(-200))
            }
          } else if (data.type === 'workflow_completed' && data.workflow_id) {
            updateWorkflow(data.workflow_id, data.final_state)
          } else if (data.type === 'agent_result' && data.workflow_id) {
            // Handle agent results
            console.log('Agent result:', data)
          } else if (data.type === 'conflict_detected' && data.workflow_id) {
            // 处理冲突检测通知
            console.log('Conflict detected:', data.conflict)
            setCurrentConflict(data.conflict)
            setConflictModalVisible(true)
            message.warning('检测到冲突需要裁决，请及时处理')
            // 刷新工作流详情以获取最新状态
            if (activeWorkflow?.id) {
              getWorkflowResults(activeWorkflow.id).then(results => {
                setActiveDetails((prev: any) => ({ ...prev, results }))
              })
            }
          } else if (data.type === 'conflict_resolved' && data.workflow_id) {
            // 处理冲突解决通知
            message.success('冲突已解决，工作流继续执行')
            setConflictModalVisible(false)
            setCurrentConflict(null)
          }
          if (data.type && data.workflow_id) {
            const messageText = data.message || data.type
            setLogs((prev) => [...prev, { timestamp: data.timestamp || new Date().toISOString(), message: messageText }].slice(-200))
          }
        } catch (error) {
          console.error('Failed to parse WebSocket message:', error)
        }
      }

      newWs.onclose = () => {
        console.log('WebSocket disconnected')
        // 自动重连
        reconnectInterval = setTimeout(connectWebSocket, 3000)
      }

      newWs.onerror = (error) => {
        console.error('WebSocket error:', error)
      }

      setWs(newWs)
    }

    if (activeWorkflow?.id) {
      connectWebSocket()
    }

    return () => {
      clearTimeout(reconnectInterval)
      if (ws) {
        ws.close()
      }
    }
  }, [activeWorkflow?.id])

  // 检测冲突并弹窗提示
  const [conflictModalVisible, setConflictModalVisible] = useState(false)
  const [currentConflict, setCurrentConflict] = useState<any>(null)
  const [resolvingConflict, setResolvingConflict] = useState(false)

  // 检查是否有冲突需要裁决
  useEffect(() => {
    if (activeDetails?.results?.conflicts && activeDetails.results.conflicts.length > 0) {
      const unresolvedConflicts = activeDetails.results.conflicts.filter((c: any) => !c.resolved)
      if (unresolvedConflicts.length > 0 && !conflictModalVisible) {
        setCurrentConflict(unresolvedConflicts[0])
        setConflictModalVisible(true)
        message.warning('检测到冲突需要裁决，请及时处理')
      }
    }
  }, [activeDetails?.results?.conflicts])

  // 处理冲突裁决
  const handleResolveConflict = async (taskId: string, selectedIndex: number) => {
    if (!activeWorkflow) return
    setResolvingConflict(true)
    try {
      const response = await fetch(`/api/workflows/${activeWorkflow.id}/resolve`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ task_id: taskId, selected_index: selectedIndex })
      })
      if (!response.ok) throw new Error('裁决失败')
      message.success('冲突已裁决，工作流将继续执行')
      setConflictModalVisible(false)
      setCurrentConflict(null)
      // 刷新工作流详情
      const results = await getWorkflowResults(activeWorkflow.id)
      setActiveDetails((prev: any) => ({ ...prev, results }))
    } catch (error) {
      console.error('Resolve conflict failed:', error)
      message.error('裁决失败')
    } finally {
      setResolvingConflict(false)
    }
  }

  // 创建带超时的 fetch 函数
  const fetchWithTimeout = async (url: string, options: RequestInit, timeout = 10000) => {
    const controller = new AbortController()
    const id = setTimeout(() => controller.abort(), timeout)

    try {
      const response = await fetch(url, {
        ...options,
        signal: controller.signal
      })
      clearTimeout(id)
      return response
    } catch (error) {
      clearTimeout(id)
      throw error
    }
  }

  const handleStartWorkflow = async (values: any) => {
    setLoading(true)
    const hide = message.loading('正在创建工作流，请稍候...', 0)

    try {
      // Step 1: 创建项目
      console.log('Step 1: Creating project...')
      const response = await fetchWithTimeout('/api/projects', {
        method: 'POST',
        headers: {
          'Content-Type': 'application/json',
        },
        body: JSON.stringify({
          name: values.projectName,
          description: values.projectDescription,
          config: {
            max_iterations: 10,
            auto_commit: true,
            parallel_tasks: true,
            max_concurrency: 3
          }
        })
      }, 15000)

      if (!response.ok) {
        throw new Error(`创建项目失败: ${response.status} ${response.statusText}`)
      }

      const project = await response.json()
      console.log('Project created:', project)

      // Step 2: 启动工作流
      console.log('Step 2: Starting workflow...')
      const startResponse = await fetchWithTimeout(`/api/workflows/${project.workflow_id}/start`, {
        method: 'POST'
      }, 15000)

      if (!startResponse.ok) {
        throw new Error(`启动工作流失败: ${startResponse.status} ${startResponse.statusText}`)
      }

      const result = await startResponse.json()
      console.log('Workflow started:', result)

      // Step 3: 添加到 store
      addWorkflow({
        id: project.workflow_id,
        project_id: project.project_id,
        name: values.projectName,
        description: values.projectDescription,
        status: 'running',
        progress: 0,
        tasks_completed: 0,
        total_tasks: 0,
        created_at: new Date().toISOString(),
        agents: []
      })

      setActiveWorkflow(project.workflow_id)
      setActiveDetails(null)
      setIsModalVisible(false)
      form.resetFields()
      message.success('✅ 工作流创建成功！正在执行中...')

    } catch (error: any) {
      console.error('Failed to start workflow:', error)
      if (error.name === 'AbortError') {
        message.error('❌ 请求超时，请检查后端服务是否正常运行')
      } else {
        message.error(`❌ 创建工作流失败: ${error.message}`)
      }
    } finally {
      hide()
      setLoading(false)
    }
  }

  const handleControlAction = async (action: string) => {
    if (!activeWorkflow) return

    try {
      if (action === 'pause') {
        await pauseWorkflow(activeWorkflow.id)
        updateWorkflow(activeWorkflow.id, { status: 'paused' })
        message.success('已暂停工作流')
      } else if (action === 'resume') {
        await resumeWorkflow(activeWorkflow.id)
        updateWorkflow(activeWorkflow.id, { status: 'running' })
        message.success('已恢复工作流')
      } else if (action === 'restart') {
        await restartWorkflow(activeWorkflow.id)
        updateWorkflow(activeWorkflow.id, { status: 'starting', progress: 0, tasks_completed: 0, total_tasks: 0 })
        setActiveDetails(null)
        message.success('已重启工作流')
      }
    } catch (error) {
      console.error('Control action failed:', error)
      message.error('操作失败')
    }
  }

  const getStatusColor = (status: string) => {
    switch (status) {
      case 'completed': return 'success'
      case 'running': return 'processing'
      case 'starting': return 'processing'
      case 'paused': return 'warning'
      case 'failed': return 'error'
      case 'created': return 'default'
      default: return 'default'
    }
  }

  const getAgentStatus = (agentName: string) => {
    // 优先从 activeWorkflow store 获取实时状态
    const current = activeWorkflow?.current_agent
    const workflowStatus = activeWorkflow?.status
    
    // 如果工作流被阻塞，检查是否有冲突
    if (workflowStatus === 'blocked') {
      // 如果当前agent是developer且存在冲突，标记为需要关注
      if (agentName === 'developer' && activeDetails?.results?.conflicts?.length > 0) {
        return 'failed' // 用红色标记表示需要处理
      }
    }
    
    if (current === agentName) return 'active'

    // 从 activeDetails (API 结果) 获取已完成状态
    if (activeDetails?.results) {
      const results = activeDetails.results
      if (agentName === 'planner' && results.planner_result) return 'completed'
      if (agentName === 'project_manager' && results.pm_result) return 'completed'
      if (agentName === 'developer' && Array.isArray(results.dev_results) && results.dev_results.length > 0) return 'completed'
      if (agentName === 'tester' && Array.isArray(results.tester_results) && results.tester_results.length > 0) return 'completed'
    }
    
    // 从 event_log 推断状态
    const agentEvents = logs.filter(log => {
      if (agentName === 'project_manager') return log.agent === 'project_manager'
      return log.agent === agentName
    })
    
    if (agentEvents.length > 0) {
      const hasCompleted = agentEvents.some(e => e.event?.includes('completed'))
      const hasFailed = agentEvents.some(e => e.event?.includes('failed'))
      if (hasCompleted) return 'completed'
      if (hasFailed) return 'failed'
    }
    
    return 'idle'
  }

  const columns = [
    {
      title: 'Workflow',
      dataIndex: 'name',
      key: 'name',
    },
    {
      title: 'Status',
      dataIndex: 'status',
      key: 'status',
      render: (status: string) => (
        <Tag color={getStatusColor(status)}>
          {status.toUpperCase()}
        </Tag>
      )
    },
    {
      title: 'Progress',
      dataIndex: 'progress',
      key: 'progress',
      render: (progress: number) => (
        <Progress percent={progress} size="small" />
      )
    },
    {
      title: 'Tasks',
      key: 'tasks',
      render: (_: any, record: any) => (
        `${record.tasks_completed}/${record.total_tasks}`
      )
    },
    {
      title: 'Created',
      dataIndex: 'created_at',
      key: 'created_at',
      render: (date: string) => new Date(date).toLocaleString()
    },
    {
      title: 'Actions',
      key: 'actions',
      render: (_: any, record: any) => (
        <Button
          size="small"
          onClick={() => setActiveWorkflow(record.id)}
          disabled={record.id === activeWorkflow?.id}
        >
          {record.id === activeWorkflow?.id ? 'Active' : 'Select'}
        </Button>
      )
    }
  ]

  const agentData = [
    { agent: 'Planner', status: getAgentStatus('planner'), icon: <FileTextOutlined /> },
    { agent: 'Project Manager', status: getAgentStatus('project_manager'), icon: <FileTextOutlined /> },
    { agent: 'Developer', status: getAgentStatus('developer'), icon: <CodeOutlined /> },
    { agent: 'Tester', status: getAgentStatus('tester'), icon: <CheckCircleOutlined /> },
  ]

  const timelineData = (() => {
    const total = activeDetails?.status?.total_tasks || 0
    let completed = 0
    const points: Array<{ time: string; progress: number }> = []
    for (const e of logs) {
      if (e.event === 'task_completed') {
        completed += 1
        const percent = total > 0 ? Math.round((completed / total) * 100) : 0
        points.push({ time: new Date(e.timestamp).toLocaleTimeString(), progress: percent })
      }
    }
    if (points.length === 0 && activeDetails?.status?.progress) {
      points.push({
        time: new Date().toLocaleTimeString(),
        progress: Math.round(activeDetails.status.progress || 0)
      })
    }
    return points.slice(-20)
  })()

  return (
    <div>
      <Row gutter={[16, 16]}>
        <Col span={24}>
          <Card
            title="Workflow Control"
            extra={
              <Button
                type="primary"
                icon={<PlayCircleOutlined />}
                onClick={() => setIsModalVisible(true)}
              >
                New Workflow
              </Button>
            }
          >
            <Row gutter={16}>
              <Col span={6}>
                <Card size="small">
                  <Statistic
                    title="Active Workflows"
                    value={workflows.filter(w => w.status === 'running').length}
                    suffix={`/ ${workflows.length}`}
                  />
                </Card>
              </Col>
              <Col span={6}>
                <Card size="small">
                  <Statistic
                    title="Success Rate"
                    value={workflows.length > 0 ?
                      Math.round((workflows.filter(w => w.status === 'completed').length / workflows.length) * 100) : 0
                    }
                    suffix="%"
                  />
                </Card>
              </Col>
              <Col span={6}>
                <Card size="small">
                  <Statistic
                    title="Total Tasks"
                    value={workflows.reduce((acc, w) => acc + w.total_tasks, 0)}
                  />
                </Card>
              </Col>
              <Col span={6}>
                <Card size="small">
                  <Statistic
                    title="Files Created"
                    value={workflows.reduce((acc, w) => acc + (w.files_created?.length || 0), 0)}
                  />
                </Card>
              </Col>
            </Row>

            {activeWorkflow && (
              <div style={{ marginTop: 20 }}>
                <Alert
                  message={`Active: ${activeWorkflow.name}`}
                  description={`Status: ${activeWorkflow.status} | Progress: ${activeWorkflow.progress}%`}
                  type="info"
                  action={
                    <div>
                      {activeWorkflow.status === 'paused' ? (
                        <Button
                          size="small"
                          icon={<PlayCircleOutlined />}
                          onClick={() => handleControlAction('resume')}
                          style={{ marginRight: 8 }}
                        >
                          Resume
                        </Button>
                      ) : (
                        <Button
                          size="small"
                          icon={<PauseCircleOutlined />}
                          onClick={() => handleControlAction('pause')}
                          style={{ marginRight: 8 }}
                        >
                          Pause
                        </Button>
                      )}
                      <Button
                        size="small"
                        icon={<ReloadOutlined />}
                        onClick={() => handleControlAction('restart')}
                      >
                        Restart
                      </Button>
                    </div>
                  }
                />
              </div>
            )}
          </Card>
        </Col>

        <Col span={12}>
          <Card title="Agent Status">
            <Row gutter={[16, 16]}>
              {agentData.map((agent, index) => (
                <Col span={12} key={index}>
                  <Card size="small">
                    <div style={{ display: 'flex', alignItems: 'center', gap: 8 }}>
                      <div style={{ fontSize: 24 }}>{agent.icon}</div>
                      <div>
                        <div style={{ fontWeight: 'bold' }}>{agent.agent}</div>
                        <Tag color={agent.status === 'active' ? 'green' : 'default'}>
                          {agent.status}
                        </Tag>
                      </div>
                    </div>
                  </Card>
                </Col>
              ))}
            </Row>
          </Card>
        </Col>

        <Col span={12}>
          <Card title="Progress Timeline">
            {timelineData.length === 0 ? (
              <Alert message="暂无进度数据" type="info" />
            ) : (
              <Line
                data={timelineData}
                xField="time"
                yField="progress"
                point={{ size: 5, shape: 'diamond' }}
                color="#1890ff"
                height={200}
              />
            )}
          </Card>
        </Col>

        <Col span={24}>
          <Card title="Workflow Details">
            {activeWorkflow ? (
              <div>
                <Alert
                  message={`Active: ${activeWorkflow.name}`}
                  description={`Status: ${activeWorkflow.status} | Progress: ${activeWorkflow.progress}%`}
                  type="info"
                  style={{ marginBottom: 12 }}
                />
                <div style={{ marginBottom: 12 }}>
                  <div>Current Agent: {activeWorkflow?.current_agent || activeDetails?.status?.current_agent || '-'}</div>
                  <div>
                    Tasks: {(activeWorkflow?.tasks_completed || activeDetails?.status?.tasks_completed || 0)} / {(activeWorkflow?.total_tasks || activeDetails?.status?.total_tasks || 0)}
                  </div>
                </div>
                {activeDetails?.results?.agent_results?.length > 0 && (
                  <div style={{ marginBottom: 12 }}>
                    <div style={{ fontWeight: 'bold' }}>Agent Results</div>
                    {activeDetails.results.agent_results.map((r: any, idx: number) => (
                      <div key={idx}>
                        {r.agent} - {r.status}
                      </div>
                    ))}
                  </div>
                )}
                {activeDetails?.results?.agent_conversations?.length > 0 && (
                  <div style={{ marginBottom: 12 }}>
                    <div style={{ fontWeight: 'bold' }}>Agent Conversations</div>
                    <div style={{ marginBottom: 8 }}>
                      <Input
                        placeholder="Search by agent / trace / summary / text"
                        value={conversationSearch}
                        onChange={(e) => setConversationSearch(e.target.value)}
                      />
                    </div>
                    <div style={{ maxHeight: 260, overflow: 'auto' }}>
                      {activeDetails.results.agent_conversations
                        .filter((c: any) => {
                          if (!conversationSearch) return true
                          const q = conversationSearch.toLowerCase()
                          const blob = [
                            c.agent,
                            c.trace_id,
                            c.summary,
                            c.content,
                            c.prompt,
                            c.response,
                            c.system
                          ]
                            .filter(Boolean)
                            .join(' ')
                            .toLowerCase()
                          return blob.includes(q)
                        })
                        .map((c: any, idx: number) => (
                        <Card
                          key={idx}
                          size="small"
                          style={{
                            marginBottom: 8,
                            borderColor: logTraceFilter && c.trace_id === logTraceFilter ? '#faad14' : undefined
                          }}
                        >
                          <div style={{ fontWeight: 'bold' }}>
                            {c.agent} {c.task_id ? `| ${c.task_id}` : ''} {c.trace_id ? `| ${c.trace_id}` : ''}
                          </div>
                          <div style={{ color: '#666', marginBottom: 4 }}>{c.summary}</div>
                          {c.trace_id && (
                            <div style={{ marginBottom: 6 }}>
                              <Button size="small" onClick={() => setLogTraceFilter(c.trace_id)}>
                                Filter Logs by Trace
                              </Button>
                            </div>
                          )}
                          <div style={{ whiteSpace: 'pre-wrap' }}>{c.content || '-'}</div>
                          {(c.prompt || c.response || c.system) && (
                            <div style={{ marginTop: 8 }}>
                              {c.system && (
                                <details style={{ marginBottom: 6 }}>
                                  <summary>System Prompt</summary>
                                  <div style={{ whiteSpace: 'pre-wrap' }}>{c.system}</div>
                                </details>
                              )}
                              {c.prompt && (
                                <details style={{ marginBottom: 6 }}>
                                  <summary>User Prompt</summary>
                                  <div style={{ whiteSpace: 'pre-wrap' }}>{c.prompt}</div>
                                </details>
                              )}
                              {c.response && (
                                <details>
                                  <summary>Model Response</summary>
                                  <div style={{ whiteSpace: 'pre-wrap' }}>{c.response}</div>
                                </details>
                              )}
                            </div>
                          )}
                        </Card>
                      ))}
                    </div>
                  </div>
                )}
                {activeDetails?.results?.errors?.length > 0 && (
                  <div style={{ marginBottom: 12 }}>
                    <div style={{ fontWeight: 'bold', color: '#ff4d4f' }}>Errors</div>
                    {activeDetails.results.errors.map((e: any, idx: number) => (
                      <div key={idx}>{e.message || e}</div>
                    ))}
                  </div>
                )}
                <div style={{ marginTop: 12 }}>
                  <div style={{ fontWeight: 'bold' }}>Logs</div>
                  <Space style={{ marginBottom: 8 }}>
                    <Select value={logLevelFilter} onChange={setLogLevelFilter} style={{ width: 140 }}>
                      <Select.Option value="all">All Levels</Select.Option>
                      <Select.Option value="info">Info</Select.Option>
                      <Select.Option value="error">Error</Select.Option>
                    </Select>
                    <Select value={logAgentFilter} onChange={setLogAgentFilter} style={{ width: 160 }}>
                      <Select.Option value="all">All Agents</Select.Option>
                      <Select.Option value="planner">Planner</Select.Option>
                    <Select.Option value="project_manager">Project Manager</Select.Option>
                      <Select.Option value="developer">Developer</Select.Option>
                      <Select.Option value="tester">Tester</Select.Option>
                      <Select.Option value="system">System</Select.Option>
                    </Select>
                    <Input
                      placeholder="Trace ID"
                      value={logTraceFilter}
                      onChange={(e) => setLogTraceFilter(e.target.value)}
                      style={{ width: 180 }}
                    />
                  </Space>
                  <div style={{ maxHeight: 240, overflow: 'auto', background: '#fafafa', padding: 8, color: '#222' }}>
                    {logs.length === 0 ? (
                      <div>No logs yet</div>
                    ) : (
                      logs
                        .filter((log) => (logLevelFilter === 'all' ? true : log.level === logLevelFilter))
                        .filter((log) => {
                          if (logAgentFilter === 'all') return true
                          if (!log.agent) return logAgentFilter === 'system'
                          if (logAgentFilter === 'project_manager') return log.agent === 'project_manager'
                          return log.agent === logAgentFilter
                        })
                        .filter((log) => {
                          if (!logTraceFilter) return true
                          return (log.trace_id || '').includes(logTraceFilter)
                        })
                        .map((log, idx) => (
                          <div
                            key={idx}
                            style={{
                              background: logTraceFilter && log.trace_id === logTraceFilter ? '#fff7e6' : undefined
                            }}
                          >
                            [{new Date(log.timestamp).toLocaleTimeString()}] {log.agent ? `[${log.agent}] ` : ''}
                            {log.trace_id ? (
                              <Button type="link" size="small" onClick={() => log.trace_id && setLogTraceFilter(log.trace_id)}>
                                [{log.trace_id}]
                              </Button>
                            ) : null}
                            {log.task_id ? ` [task:${log.task_id}]` : ''}{log.file_path ? ` [file:${log.file_path}]` : ''}{typeof log.exit_code === 'number' ? ` [exit:${log.exit_code}]` : ''} {log.message}
                          </div>
                        ))
                    )}
                  </div>
                </div>
              </div>
            ) : (
              <Alert message="No active workflow" type="warning" />
            )}
          </Card>
        </Col>

        <Col span={24}>
          <Card title="Recent Workflows">
            <Table
              columns={columns}
              dataSource={workflows}
              rowKey="id"
              pagination={{ pageSize: 5 }}
              size="small"
            />
          </Card>
        </Col>
      </Row>

      {/* 冲突裁决弹窗 */}
      <Modal
        title={
          <span>
            <ExclamationCircleOutlined style={{ color: '#faad14', marginRight: 8 }} />
            冲突裁决
          </span>
        }
        open={conflictModalVisible}
        onCancel={() => setConflictModalVisible(false)}
        footer={[
          <Button key="close" onClick={() => setConflictModalVisible(false)}>
            稍后处理
          </Button>
        ]}
        width={800}
      >
        {currentConflict ? (
          <div>
            <Alert
              message="检测到冲突"
              description={`任务 "${currentConflict.task_id}" 产生了多个不同的输出结果，需要您选择使用哪一个方案继续执行。`}
              type="warning"
              showIcon
              style={{ marginBottom: 16 }}
            />
            <div style={{ marginBottom: 16 }}>
              <strong>冲突原因:</strong> {currentConflict.reason || 'multiple_outputs'}
            </div>
            <div>
              <strong>候选方案:</strong>
              {(currentConflict.candidates || []).map((candidate: any, index: number) => (
                <Card
                  key={`${currentConflict.task_id}-${index}`}
                  size="small"
                  style={{ marginTop: 12, marginBottom: 12 }}
                  title={`方案 ${index + 1}`}
                  extra={
                    <Button
                      type="primary"
                      size="small"
                      loading={resolvingConflict}
                      onClick={() => handleResolveConflict(currentConflict.task_id, index)}
                    >
                      选择此方案
                    </Button>
                  }
                >
                  <div style={{ maxHeight: 200, overflow: 'auto' }}>
                    <div style={{ marginBottom: 8 }}>
                      <strong>状态:</strong> {candidate.status}
                    </div>
                    <div style={{ marginBottom: 8 }}>
                      <strong>任务描述:</strong> {candidate.task_description || '-'}
                    </div>
                    {candidate.explanation && (
                      <div style={{ marginBottom: 8 }}>
                        <strong>说明:</strong>
                        <div style={{ whiteSpace: 'pre-wrap', background: '#f5f5f5', padding: 8, marginTop: 4 }}>
                          {candidate.explanation}
                        </div>
                      </div>
                    )}
                    {candidate.files_created && candidate.files_created.length > 0 && (
                      <div>
                        <strong>创建的文件:</strong>
                        <ul>
                          {candidate.files_created.map((f: string, i: number) => (
                            <li key={i}>{f}</li>
                          ))}
                        </ul>
                      </div>
                    )}
                  </div>
                </Card>
              ))}
            </div>
          </div>
        ) : (
          <div>无冲突信息</div>
        )}
      </Modal>

      <Modal
        title="Start New Workflow"
        open={isModalVisible}
        onCancel={() => setIsModalVisible(false)}
        footer={null}
      >
        <Form
          form={form}
          layout="vertical"
          onFinish={handleStartWorkflow}
        >
          <Form.Item
            name="projectName"
            label="Project Name"
            rules={[{ required: true, message: 'Please enter project name' }]}
          >
            <Input placeholder="e.g., Simple Calculator" />
          </Form.Item>
          <Form.Item
            name="projectDescription"
            label="Project Description"
            rules={[{ required: true, message: 'Please enter project description' }]}
          >
            <TextArea
              rows={4}
              placeholder="Describe the software project requirements..."
            />
          </Form.Item>
          <Form.Item>
            <Button type="primary" htmlType="submit" block loading={loading}>
              Start Workflow
            </Button>
          </Form.Item>
        </Form>
      </Modal>
    </div>
  )
}

export default Dashboard
