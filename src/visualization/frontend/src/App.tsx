import React, { useState } from 'react';
import { Layout, ConfigProvider, theme, Menu } from 'antd';
import {
  DashboardOutlined,
  FolderOutlined,
  RobotOutlined,
  ApiOutlined,
  MessageOutlined,
  WarningOutlined,
} from '@ant-design/icons';
import Dashboard from './components/Dashboard';
import WorkflowVisualizer from './components/WorkflowVisualizer';
import ProjectManagement from './components/ProjectManagement';
import ModelConfiguration from './components/ModelConfiguration';
import AgentConfiguration from './components/AgentConfiguration';
import AgentConversations from './components/AgentConversations';
import ErrorLogs from './components/ErrorLogs';
import './App.css';

const { Header, Content, Sider } = Layout;

type MenuItem = {
  key: string;
  icon: React.ReactNode;
  label: string;
};

const menuItems: MenuItem[] = [
  {
    key: 'dashboard',
    icon: <DashboardOutlined />,
    label: '工作流监控',
  },
  {
    key: 'projects',
    icon: <FolderOutlined />,
    label: '项目管理',
  },
  {
    key: 'conversations',
    icon: <MessageOutlined />,
    label: '智能体对话',
  },
  {
    key: 'agents',
    icon: <RobotOutlined />,
    label: '智能体配置',
  },
  {
    key: 'models',
    icon: <ApiOutlined />,
    label: '模型管理',
  },
  {
    key: 'errors',
    icon: <WarningOutlined />,
    label: '错误日志',
  },
];

const App: React.FC = () => {
  const [selectedMenu, setSelectedMenu] = useState('dashboard');
  const [showSider, setShowSider] = useState(true);

  const renderContent = () => {
    switch (selectedMenu) {
      case 'dashboard':
        return (
          <Layout>
            {showSider && (
              <Sider width={300} theme="light" style={{ padding: '20px' }}>
                <WorkflowVisualizer />
              </Sider>
            )}
            <Content style={{ padding: '24px' }}>
              <Dashboard />
            </Content>
          </Layout>
        );
      case 'projects':
        return (
          <Content style={{ padding: '24px' }}>
            <ProjectManagement />
          </Content>
        );
      case 'conversations':
        return (
          <Content style={{ padding: '24px' }}>
            <AgentConversations />
          </Content>
        );
      case 'agents':
        return (
          <Content style={{ padding: '24px' }}>
            <AgentConfiguration />
          </Content>
        );
      case 'models':
        return (
          <Content style={{ padding: '24px' }}>
            <ModelConfiguration />
          </Content>
        );
      case 'errors':
        return (
          <Content>
            <ErrorLogs />
          </Content>
        );
      default:
        return (
          <Content style={{ padding: '24px' }}>
            <Dashboard />
          </Content>
        );
    }
  };

  return (
    <ConfigProvider
      theme={{
        algorithm: theme.darkAlgorithm,
        token: {
          colorPrimary: '#1890ff',
        },
      }}
    >
      <Layout style={{ minHeight: '100vh' }}>
        <Header style={{ display: 'flex', alignItems: 'center', padding: '0 24px' }}>
          <div style={{ fontSize: '20px', fontWeight: 'bold', marginRight: '48px' }}>
            🤖 Engineering Agent Team
          </div>
          <Menu
            theme="dark"
            mode="horizontal"
            selectedKeys={[selectedMenu]}
            items={menuItems}
            onClick={({ key }) => {
              setSelectedMenu(key);
              // Show sider only for dashboard
              setShowSider(key === 'dashboard');
            }}
            style={{ flex: 1, minWidth: 0 }}
          />
        </Header>
        {renderContent()}
      </Layout>
    </ConfigProvider>
  );
};

export default App;