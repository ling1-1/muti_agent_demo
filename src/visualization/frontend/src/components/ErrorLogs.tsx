import React, { useState, useEffect } from 'react'
import {
  Card,
  Table,
  Tag,
  Button,
  Select,
  Input,
  Space,
  Alert,
  Statistic,
  Row,
  Col,
  DatePicker,
  Modal,
  message,
  Tooltip,
  Badge,
  Drawer
} from 'antd'
import {
  ReloadOutlined,
  DownloadOutlined,
  DeleteOutlined,
  ExclamationCircleOutlined,
  WarningOutlined,
  InfoCircleOutlined,
  FileTextOutlined,
  SearchOutlined,
  ClearOutlined
} from '@ant-design/icons'
import { getErrorLogs, getErrorSummary, cleanupErrorLogs, downloadErrorLogs, ErrorLog, ErrorSummary } from '../services/api'
import type { RangePickerProps } from 'antd/es/date-picker'

const { RangePicker } = DatePicker
const { Option } = Select

interface ErrorDetailProps {
  error: ErrorLog | null
  visible: boolean
  onClose: () => void
}

const ErrorDetailDrawer: React.FC<ErrorDetailProps> = ({ error, visible, onClose }) => {
  if (!error) return null

  return (
    <Drawer
      title="错误详情"
      placement="right"
      width={700}
      onClose={onClose}
      open={visible}
    >
      <div style={{ marginBottom: 16 }}>
        <div style={{ marginBottom: 8 }}>
          <strong>时间:</strong> {new Date(error.timestamp).toLocaleString()}
        </div>
        <div style={{ marginBottom: 8 }}>
          <strong>级别:</strong>{' '}
          <Tag color={
            error.level === 'CRITICAL' ? 'red' :
            error.level === 'ERROR' ? 'orange' :
            'gold'
          }>
            {error.level}
          </Tag>
        </div>
        <div style={{ marginBottom: 8 }}>
          <strong>来源:</strong> {error.logger || 'unknown'}
        </div>
        <div style={{ marginBottom: 16 }}>
          <strong>消息:</strong>
          <div style={{ 
            background: '#080808', 
            padding: 12, 
            borderRadius: 4,
            marginTop: 8,
            whiteSpace: 'pre-wrap',
            wordBreak: 'break-word'
          }}>
            {error.message}
          </div>
        </div>
        
        {error.context && Object.keys(error.context).length > 0 && (
          <div style={{ marginBottom: 16 }}>
            <strong>上下文信息:</strong>
            <pre style={{ 
              background: '#080808', 
              padding: 12, 
              borderRadius: 4,
              marginTop: 8,
              overflow: 'auto',
              maxHeight: 200
            }}>
              {JSON.stringify(error.context, null, 2)}
            </pre>
          </div>
        )}
        
        {error.exception && (
          <div>
            <strong>异常信息:</strong>
            <div style={{ marginTop: 8 }}>
              <Tag color="red">{error.exception.type}</Tag>
              <div style={{ 
                background: '#080808', 
                padding: 12, 
                borderRadius: 4,
                marginTop: 8,
                border: '1px solid #ffccc7'
              }}>
                {error.exception.message}
              </div>
              {error.exception.traceback && error.exception.traceback.length > 0 && (
                <div style={{ marginTop: 16 }}>
                  <strong>堆栈跟踪:</strong>
                  <pre style={{ 
                    background: '#262626', 
                    color: '#d9d9d9',
                    padding: 12, 
                    borderRadius: 4,
                    marginTop: 8,
                    overflow: 'auto',
                    maxHeight: 400,
                    fontSize: 12,
                    fontFamily: 'monospace'
                  }}>
                    {error.exception.traceback.join('')}
                  </pre>
                </div>
              )}
            </div>
          </div>
        )}
      </div>
    </Drawer>
  )
}

const ErrorLogs: React.FC = () => {
  const [logs, setLogs] = useState<ErrorLog[]>([])
  const [summary, setSummary] = useState<ErrorSummary | null>(null)
  const [loading, setLoading] = useState(false)
  const [selectedError, setSelectedError] = useState<ErrorLog | null>(null)
  const [detailVisible, setDetailVisible] = useState(false)
  
  // 筛选条件
  const [levelFilter, setLevelFilter] = useState<string>('')
  const [loggerFilter, setLoggerFilter] = useState<string>('')
  const [keywordFilter, setKeywordFilter] = useState<string>('')
  const [daysFilter, setDaysFilter] = useState<number>(7)
  const [limitFilter, setLimitFilter] = useState<number>(100)

  // 加载数据
  const loadData = async () => {
    setLoading(true)
    try {
      const [logsData, summaryData] = await Promise.all([
        getErrorLogs({
          level: levelFilter || undefined,
          logger: loggerFilter || undefined,
          keyword: keywordFilter || undefined,
          days: daysFilter,
          limit: limitFilter
        }),
        getErrorSummary(daysFilter)
      ])
      setLogs(logsData.errors)
      setSummary(summaryData)
    } catch (error) {
      console.error('Failed to load error logs:', error)
      message.error('加载错误日志失败')
    } finally {
      setLoading(false)
    }
  }

  useEffect(() => {
    loadData()
  }, [])

  // 自动刷新（每30秒）
  useEffect(() => {
    const interval = setInterval(() => {
      loadData()
    }, 30000)
    return () => clearInterval(interval)
  }, [levelFilter, loggerFilter, keywordFilter, daysFilter, limitFilter])

  // 处理下载
  const handleDownload = async () => {
    try {
      const blob = await downloadErrorLogs(daysFilter)
      const url = window.URL.createObjectURL(blob)
      const link = document.createElement('a')
      link.href = url
      link.download = `error_logs_${new Date().toISOString().slice(0, 10)}.txt`
      document.body.appendChild(link)
      link.click()
      document.body.removeChild(link)
      window.URL.revokeObjectURL(url)
      message.success('错误日志下载成功')
    } catch (error) {
      console.error('Failed to download error logs:', error)
      message.error('下载失败')
    }
  }

  // 处理清理
  const handleCleanup = () => {
    Modal.confirm({
      title: '清理旧日志',
      content: `确定要清理 ${daysFilter} 天前的错误日志吗？`,
      onOk: async () => {
        try {
          const result = await cleanupErrorLogs(daysFilter)
          message.success(result.message)
          loadData()
        } catch (error) {
          console.error('Failed to cleanup error logs:', error)
          message.error('清理失败')
        }
      }
    })
  }

  // 获取日志级别图标
  const getLevelIcon = (level: string) => {
    switch (level) {
      case 'CRITICAL':
        return <ExclamationCircleOutlined style={{ color: '#ff4d4f' }} />
      case 'ERROR':
        return <WarningOutlined style={{ color: '#faad14' }} />
      case 'WARNING':
        return <InfoCircleOutlined style={{ color: '#1890ff' }} />
      default:
        return <InfoCircleOutlined />
    }
  }

  // 获取日志级别颜色
  const getLevelColor = (level: string): string => {
    switch (level) {
      case 'CRITICAL':
        return 'red'
      case 'ERROR':
        return 'orange'
      case 'WARNING':
        return 'gold'
      default:
        return 'default'
    }
  }

  // 表格列定义
  const columns = [
    {
      title: '级别',
      dataIndex: 'level',
      key: 'level',
      width: 80,
      render: (level: string) => (
        <Tag color={getLevelColor(level)} icon={getLevelIcon(level)}>
          {level}
        </Tag>
      )
    },
    {
      title: '时间',
      dataIndex: 'timestamp',
      key: 'timestamp',
      width: 180,
      render: (timestamp: string) => new Date(timestamp).toLocaleString()
    },
    {
      title: '来源',
      dataIndex: 'logger',
      key: 'logger',
      width: 200,
      ellipsis: true
    },
    {
      title: '消息',
      dataIndex: 'message',
      key: 'message',
      ellipsis: true,
      render: (message: string, record: ErrorLog) => (
        <span>
          {message}
          {record.exception && (
            <Tag color="red" style={{ marginLeft: 8 }}>有异常</Tag>
          )}
        </span>
      )
    },
    {
      title: '操作',
      key: 'action',
      width: 100,
      render: (_: any, record: ErrorLog) => (
        <Button
          size="small"
          type="link"
          onClick={() => {
            setSelectedError(record)
            setDetailVisible(true)
          }}
        >
          详情
        </Button>
      )
    }
  ]

  return (
    <div style={{ padding: 24 }}>
      <Card
        title={
          <Space>
            <FileTextOutlined />
            <span>错误日志</span>
            {summary && summary.total_errors > 0 && (
              <Badge
                count={summary.total_errors}
                style={{ backgroundColor: '#ff4d4f' }}
              />
            )}
          </Space>
        }
        extra={
          <Space>
            <Tooltip title="下载日志">
              <Button
                icon={<DownloadOutlined />}
                onClick={handleDownload}
              >
                下载
              </Button>
            </Tooltip>
            <Tooltip title="清理旧日志">
              <Button
                icon={<DeleteOutlined />}
                danger
                onClick={handleCleanup}
              >
                清理
              </Button>
            </Tooltip>
            <Tooltip title="刷新">
              <Button
                icon={<ReloadOutlined />}
                onClick={loadData}
                loading={loading}
              >
                刷新
              </Button>
            </Tooltip>
          </Space>
        }
      >
        {/* 统计信息 */}
        {summary && (
          <Row gutter={16} style={{ marginBottom: 24 }}>
            <Col span={6}>
              <Card size="small">
                <Statistic
                  title="错误总数"
                  value={summary.total_errors}
                  valueStyle={{ color: '#ff4d4f' }}
                  prefix={<ExclamationCircleOutlined />}
                />
              </Card>
            </Col>
            <Col span={6}>
              <Card size="small">
                <Statistic
                  title="警告总数"
                  value={summary.total_warnings}
                  valueStyle={{ color: '#faad14' }}
                  prefix={<WarningOutlined />}
                />
              </Card>
            </Col>
            <Col span={6}>
              <Card size="small">
                <Statistic
                  title="严重错误"
                  value={summary.total_critical}
                  valueStyle={{ color: '#a8071a' }}
                  prefix={<ExclamationCircleOutlined />}
                />
              </Card>
            </Col>
            <Col span={6}>
              <Card size="small">
                <Statistic
                  title="统计周期"
                  value={summary.period_days}
                  suffix="天"
                />
              </Card>
            </Col>
          </Row>
        )}

        {/* 筛选条件 */}
        <Space wrap style={{ marginBottom: 16 }}>
          <Select
            placeholder="日志级别"
            allowClear
            style={{ width: 120 }}
            value={levelFilter || undefined}
            onChange={setLevelFilter}
          >
            <Option value="">全部</Option>
            <Option value="CRITICAL">严重</Option>
            <Option value="ERROR">错误</Option>
            <Option value="WARNING">警告</Option>
          </Select>

          <Input
            placeholder="来源过滤 (如: src.agents.developer)"
            style={{ width: 250 }}
            value={loggerFilter}
            onChange={(e) => setLoggerFilter(e.target.value)}
            prefix={<SearchOutlined />}
            allowClear
          />

          <Input
            placeholder="关键词搜索"
            style={{ width: 200 }}
            value={keywordFilter}
            onChange={(e) => setKeywordFilter(e.target.value)}
            allowClear
          />

          <Select
            placeholder="时间范围"
            style={{ width: 120 }}
            value={daysFilter}
            onChange={setDaysFilter}
          >
            <Option value={1}>最近1天</Option>
            <Option value={7}>最近7天</Option>
            <Option value={30}>最近30天</Option>
            <Option value={90}>最近90天</Option>
          </Select>

          <Select
            placeholder="显示条数"
            style={{ width: 100 }}
            value={limitFilter}
            onChange={setLimitFilter}
          >
            <Option value={50}>50条</Option>
            <Option value={100}>100条</Option>
            <Option value={200}>200条</Option>
            <Option value={500}>500条</Option>
          </Select>

          <Button
            type="primary"
            icon={<SearchOutlined />}
            onClick={loadData}
            loading={loading}
          >
            查询
          </Button>

          <Button
            icon={<ClearOutlined />}
            onClick={() => {
              setLevelFilter('')
              setLoggerFilter('')
              setKeywordFilter('')
              setDaysFilter(7)
              setLimitFilter(100)
            }}
          >
            重置
          </Button>
        </Space>

        {/* 日志列表 */}
        <Table
          columns={columns}
          dataSource={logs}
          rowKey={(record) => `${record.timestamp}-${record.logger}-${record.message}`}
          loading={loading}
          pagination={{
            pageSize: 10,
            showSizeChanger: true,
            showTotal: (total) => `共 ${total} 条`
          }}
          size="small"
          scroll={{ x: 'max-content' }}
          onRow={(record) => ({
            onClick: () => {
              setSelectedError(record)
              setDetailVisible(true)
            },
            style: { cursor: 'pointer' }
          })}
        />

        {/* 按来源统计 */}
        {summary && summary.by_logger && Object.keys(summary.by_logger).length > 0 && (
          <Card
            size="small"
            title="按来源统计"
            style={{ marginTop: 16 }}
          >
            <Space wrap>
              {Object.entries(summary.by_logger)
                .sort(([, a], [, b]) => b - a)
                .map(([logger, count]) => (
                  <Tag key={logger} color="blue">
                    {logger}: {count}
                  </Tag>
                ))}
            </Space>
          </Card>
        )}
      </Card>

      {/* 错误详情抽屉 */}
      <ErrorDetailDrawer
        error={selectedError}
        visible={detailVisible}
        onClose={() => {
          setDetailVisible(false)
          setSelectedError(null)
        }}
      />
    </div>
  )
}

export default ErrorLogs