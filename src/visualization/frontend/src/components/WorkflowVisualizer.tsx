import React, { useEffect, useState } from 'react'
import { Card, Timeline, Tag, List, Avatar, Progress, Empty } from 'antd'
import { CheckCircleOutlined, ClockCircleOutlined, CloseCircleOutlined, PlayCircleOutlined, CodeOutlined, FileTextOutlined, TeamOutlined } from '@ant-design/icons'
import { useWorkflowStore } from '../stores/workflowStore'
import { getWorkflowStatus, getWorkflowResults } from '../services/api'

interface Activity {
  agent: string
  action: string
  time: string
  status: string
}

const WorkflowVisualizer: React.FC = () => {
  const { activeWorkflow } = useWorkflowStore()
  const [details, setDetails] = useState<any>(null)

  // 初始加载和定期刷新
  useEffect(() => {
    const loadDetails = async () => {
      if (!activeWorkflow) {
        setDetails(null)
        return
      }
      try {
        const [status, results] = await Promise.all([
          getWorkflowStatus(activeWorkflow.id).catch(() => null),
          getWorkflowResults(activeWorkflow.id).catch(() => null)
        ])
        setDetails({ status, results })
      } catch {
        setDetails(null)
      }
    }
    
    loadDetails()
    
    // 每 3 秒刷新一次以获取实时状态
    const interval = setInterval(loadDetails, 3000)
    return () => clearInterval(interval)
  }, [activeWorkflow?.id])

  // 优先使用 API 返回的 event_log，如果没有则使用 store 中的（通过 WebSocket 更新）
  const eventLog = (details?.results?.event_log?.length ? details.results.event_log : null) 
    || activeWorkflow?.event_log 
    || []

  const findEventTime = (eventName: string) => {
    const e = [...eventLog].reverse().find((x: any) => x.event === eventName)
    return e?.timestamp ? new Date(e.timestamp).toLocaleTimeString() : 'Pending'
  }

  const currentAgent = details?.status?.current_agent || activeWorkflow?.current_agent
  
  // 从 event_log 推断智能体是否已完成（支持进行中工作流的实时显示）
  const hasEvent = (eventName: string) => eventLog.some((e: any) => e.event === eventName)
  const isCompleted = (agentName: string) => {
    // 优先检查 results（已完成工作流）
    if (agentName === 'planner') return details?.results?.planner_result || hasEvent('planner_completed')
    if (agentName === 'project_manager') return details?.results?.pm_result || hasEvent('project_manager_completed')
    if (agentName === 'developer') return (details?.results?.dev_results || []).length > 0 || hasEvent('developer_completed')
    if (agentName === 'tester') return (details?.results?.tester_results || []).length > 0 || hasEvent('tester_completed')
    return false
  }
  
  const workflowSteps = [
    {
      title: 'Planner',
      status: isCompleted('planner') ? 'completed' : currentAgent === 'planner' ? 'active' : 'pending',
      description: isCompleted('planner') ? 'Planning completed' : 'Planning',
      icon: <FileTextOutlined />,
      time: findEventTime('planner_completed')
    },
    {
      title: 'Project Manager',
      status: isCompleted('project_manager') ? 'completed' : currentAgent === 'project_manager' ? 'active' : 'pending',
      description: isCompleted('project_manager') ? 'Task breakdown completed' : 'Task breakdown',
      icon: <TeamOutlined />,
      time: findEventTime('project_manager_completed')
    },
    {
      title: 'Developer',
      status: isCompleted('developer') ? 'completed' : currentAgent === 'developer' ? 'active' : 'pending',
      description: currentAgent === 'developer' ? 'Implementing tasks' : isCompleted('developer') ? 'Implementation completed' : 'Implementation',
      icon: <CodeOutlined />,
      time: findEventTime('developer_completed') || findEventTime('task_completed')
    },
    {
      title: 'Tester',
      status: isCompleted('tester') ? 'completed' : currentAgent === 'tester' ? 'active' : 'pending',
      description: currentAgent === 'tester' ? 'Running tests' : isCompleted('tester') ? 'Testing completed' : 'Testing',
      icon: <CheckCircleOutlined />,
      time: findEventTime('tester_completed')
    },
    {
      title: 'Review',
      status: details?.results?.workflow_status === 'completed' || hasEvent('workflow_completed') ? 'completed' : currentAgent ? 'pending' : 'pending',
      description: details?.results?.workflow_status === 'completed' || hasEvent('workflow_completed') ? 'Review completed' : 'Final review',
      icon: <CheckCircleOutlined />,
      time: details?.results?.end_time ? new Date(details.results.end_time).toLocaleTimeString() : 'Pending'
    }
  ]

  const recentActivities: Activity[] = eventLog.slice(-8).reverse().map((e: any) => ({
    agent: e.event?.split('_')[0] || 'system',
    action: e.event,
    time: e.timestamp ? new Date(e.timestamp).toLocaleTimeString() : '',
    status: e.level === 'error' ? 'failed' : e.event?.includes('start') ? 'in-progress' : 'success'
  }))

  const getStatusIcon = (status: string) => {
    switch (status) {
      case 'completed':
        return <CheckCircleOutlined style={{ color: '#52c41a' }} />
      case 'active':
        return <PlayCircleOutlined style={{ color: '#1890ff' }} />
      case 'pending':
        return <ClockCircleOutlined style={{ color: '#faad14' }} />
      case 'failed':
        return <CloseCircleOutlined style={{ color: '#ff4d4f' }} />
      default:
        return <ClockCircleOutlined />
    }
  }

  const getStatusColor = (status: string) => {
    switch (status) {
      case 'success': return 'green'
      case 'in-progress': return 'blue'
      case 'pending': return 'orange'
      case 'failed': return 'red'
      default: return 'default'
    }
  }

  const agentStats = (() => {
    const stats = [
      { agent: 'Planner', key: 'planner' },
      { agent: 'Project Manager', key: 'project_manager' },
      { agent: 'Developer', key: 'developer' },
      { agent: 'Tester', key: 'tester' }
    ]
    const results = details?.results?.agent_results || []
    return stats.map((s) => {
      const items = results.filter((r: any) => r.agent === s.key)
      if (items.length > 0) {
        const completed = items.filter((r: any) => r.status === 'completed').length
        const total = items.length || 0
        const percent = total > 0 ? Math.round((completed / total) * 100) : 0
        return { agent: s.agent, success: percent }
      }
      return { agent: s.agent, success: 0 }
    })
  })()

  if (!activeWorkflow) {
    return <Empty description="暂无工作流" />
  }

  return (
    <div style={{ display: 'flex', flexDirection: 'column', gap: 16 }}>
      <Card title="Workflow Progress" size="small">
        <div style={{ textAlign: 'center', marginBottom: 16 }}>
          <Progress
            type="dashboard"
            percent={Math.round(details?.status?.progress || activeWorkflow?.progress || 0)}
            format={(percent) => `${percent}% Complete`}
          />
        </div>

        <Timeline>
          {workflowSteps.map((step, index) => (
            <Timeline.Item
              key={index}
              dot={getStatusIcon(step.status)}
              color={step.status === 'completed' ? 'green' : step.status === 'active' ? 'blue' : 'gray'}
            >
              <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center' }}>
                <div>
                  <div style={{ fontWeight: 'bold' }}>{step.title}</div>
                  <div style={{ fontSize: 12, color: '#666' }}>{step.description}</div>
                </div>
                <Tag color={step.status === 'completed' ? 'success' : step.status === 'active' ? 'processing' : 'default'}>
                  {step.time}
                </Tag>
              </div>
            </Timeline.Item>
          ))}
        </Timeline>
      </Card>

      <Card title="Recent Activities" size="small">
        {recentActivities.length === 0 ? (
          <Empty description="暂无活动" />
        ) : (
          <List
            size="small"
            dataSource={recentActivities}
            renderItem={(item: Activity) => (
              <List.Item>
                <List.Item.Meta
                  avatar={<Avatar size="small" icon={item.agent === 'Git' ? <CodeOutlined /> : <TeamOutlined />} />}
                  title={
                    <div style={{ display: 'flex', justifyContent: 'space-between' }}>
                      <span>{item.agent}</span>
                      <Tag color={getStatusColor(item.status)}>
                        {item.status}
                      </Tag>
                    </div>
                  }
                  description={
                    <div>
                      <div>{item.action}</div>
                      <div style={{ fontSize: 11, color: '#999' }}>{item.time}</div>
                    </div>
                  }
                />
              </List.Item>
            )}
          />
        )}
      </Card>

      <Card title="Agent Statistics" size="small">
        {agentStats.length === 0 ? (
          <Empty description="暂无统计" />
        ) : (
          <div style={{ display: 'flex', flexDirection: 'column', gap: 8 }}>
            {agentStats.map((stat, index) => (
              <div key={index}>
                <div style={{ display: 'flex', justifyContent: 'space-between', marginBottom: 4 }}>
                  <span>{stat.agent}</span>
                  <span>{stat.success}%</span>
                </div>
                <Progress
                  percent={stat.success}
                  size="small"
                  status="active"
                  strokeColor={stat.success > 90 ? '#52c41a' : stat.success > 80 ? '#1890ff' : '#faad14'}
                />
              </div>
            ))}
          </div>
        )}
      </Card>
    </div>
  )
}

export default WorkflowVisualizer
