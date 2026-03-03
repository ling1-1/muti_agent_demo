// API service for model management
const API_BASE_URL = 'http://localhost:8000';

export interface Provider {
  id: number;
  name: string;
  provider_type: string;
  base_url: string | null;
  api_key: string | null;
  config: any;
  is_active: boolean;
  created_at: string;
  updated_at: string;
}

export interface ProxyConfig {
  enabled: boolean;
  http_proxy?: string | null;
  https_proxy?: string | null;
}
export interface Model {
  id: number;
  name: string;
  model_id: string;
  provider_id: number;
  description: string | null;
  context_length: number | null;
  max_tokens: number;
  temperature: number;
  cost_per_token: number | null;
  is_active: boolean;
  capabilities: any;
  config: any;
  created_at: string;
  updated_at: string;
  provider_name?: string;
}

export interface AgentAssignment {
  id: number;
  agent_role: string;
  model_id: number;
  workflow_id: string | null;
  is_default: boolean;
  config: any;
  created_at: string;
  updated_at: string;
  model_name?: string;
  model_id_str?: string;
}

// Provider APIs
export const getProviders = async (): Promise<Provider[]> => {
  const response = await fetch(`${API_BASE_URL}/api/models/providers`);
  if (!response.ok) throw new Error('Failed to fetch providers');
  return response.json();
};

export const createProvider = async (provider: Partial<Provider>): Promise<Provider> => {
  const response = await fetch(`${API_BASE_URL}/api/models/providers`, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(provider),
  });
  if (!response.ok) throw new Error('Failed to create provider');
  return response.json();
};

export const updateProvider = async (id: number, provider: Partial<Provider>): Promise<Provider> => {
  const response = await fetch(`${API_BASE_URL}/api/models/providers/${id}`, {
    method: 'PUT',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(provider),
  });
  if (!response.ok) throw new Error('Failed to update provider');
  return response.json();
};

export const testProvider = async (id: number): Promise<any> => {
  const response = await fetch(`${API_BASE_URL}/api/models/providers/${id}/test`, {
    method: 'POST',
  });
  if (!response.ok) {
    let detail = 'Failed to test provider';
    try {
      const data = await response.json();
      if (data?.detail) detail = data.detail;
    } catch {
      // ignore parsing errors
    }
    throw new Error(detail);
  }
  return response.json();
};

export const importProviderModels = async (id: number): Promise<{ created: number; skipped: number }> => {
  const response = await fetch(`${API_BASE_URL}/api/models/providers/${id}/import-models`, {
    method: 'POST',
  });
  if (!response.ok) throw new Error('Failed to import models');
  return response.json();
};

export const getProxyConfig = async (): Promise<ProxyConfig> => {
  const response = await fetch(`${API_BASE_URL}/api/models/proxy`);
  if (!response.ok) throw new Error('Failed to fetch proxy config');
  return response.json();
};

export const setProxyConfig = async (config: ProxyConfig): Promise<ProxyConfig> => {
  const response = await fetch(`${API_BASE_URL}/api/models/proxy`, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(config),
  });
  if (!response.ok) throw new Error('Failed to set proxy config');
  return response.json();
};

export const testProxy = async (): Promise<any> => {
  const response = await fetch(`${API_BASE_URL}/api/models/proxy/test`, {
    method: 'POST',
  });
  if (!response.ok) throw new Error('Failed to test proxy');
  return response.json();
};

export const getProvider = async (id: number): Promise<Provider> => {
  const response = await fetch(`${API_BASE_URL}/api/models/providers/${id}`);
  if (!response.ok) throw new Error('Failed to fetch provider');
  return response.json();
};

// Model APIs
export const getModels = async (activeOnly: boolean = true): Promise<Model[]> => {
  const response = await fetch(`${API_BASE_URL}/api/models/models?active_only=${activeOnly}`);
  if (!response.ok) throw new Error('Failed to fetch models');
  return response.json();
};

export const createModel = async (model: Partial<Model>): Promise<Model> => {
  const response = await fetch(`${API_BASE_URL}/api/models/models`, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(model),
  });
  if (!response.ok) throw new Error('Failed to create model');
  return response.json();
};

export const updateModel = async (id: number, model: Partial<Model>): Promise<Model> => {
  const response = await fetch(`${API_BASE_URL}/api/models/models/${id}`, {
    method: 'PUT',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(model),
  });
  if (!response.ok) throw new Error('Failed to update model');
  return response.json();
};

export const getAvailableModels = async (agentRole?: string): Promise<Model[]> => {
  const url = agentRole
    ? `${API_BASE_URL}/api/models/models/available?agent_role=${agentRole}`
    : `${API_BASE_URL}/api/models/models/available`;
  const response = await fetch(url);
  if (!response.ok) throw new Error('Failed to fetch available models');
  return response.json();
};

export const testModel = async (
  modelId: number,
  payload: { prompt: string; system?: string; max_tokens?: number; temperature?: number }
): Promise<any> => {
  const response = await fetch(`${API_BASE_URL}/api/models/models/${modelId}/test`, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(payload),
  });
  if (!response.ok) {
    let detail = 'Failed to test model';
    try {
      const data = await response.json();
      if (data?.detail) detail = data.detail;
    } catch {
      // ignore parsing errors
    }
    throw new Error(detail);
  }
  return response.json();
};

// Agent Assignment APIs
export const getAgentModel = async (agentRole: string, workflowId?: string): Promise<AgentAssignment | null> => {
  const url = workflowId
    ? `${API_BASE_URL}/api/models/agents/${agentRole}/model?workflow_id=${workflowId}`
    : `${API_BASE_URL}/api/models/agents/${agentRole}/model`;
  const response = await fetch(url);
  if (response.status === 404) return null;
  if (!response.ok) throw new Error('Failed to fetch agent model');
  return response.json();
};

export const setAgentModel = async (
  agentRole: string,
  assignment: Partial<AgentAssignment>
): Promise<AgentAssignment> => {
  const response = await fetch(`${API_BASE_URL}/api/models/agents/${agentRole}/model`, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(assignment),
  });
  if (!response.ok) throw new Error('Failed to set agent model');
  return response.json();
};

export const getDefaultAssignments = async (): Promise<Record<string, AgentAssignment | null>> => {
  const response = await fetch(`${API_BASE_URL}/api/models/agents/defaults`);
  if (!response.ok) throw new Error('Failed to fetch default assignments');
  return response.json();
};

// Project APIs
export const getProjects = async (): Promise<any[]> => {
  const response = await fetch(`${API_BASE_URL}/api/projects`);
  if (!response.ok) throw new Error('Failed to fetch projects');
  const data = await response.json();
  return data.projects || [];
};

export const createProject = async (project: {
  name: string;
  description: string;
  config?: any;
  agent_settings?: Record<string, number>;
}): Promise<any> => {
  const response = await fetch(`${API_BASE_URL}/api/projects`, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(project),
  });
  if (!response.ok) throw new Error('Failed to create project');
  return response.json();
};

export const pickProjectDirectory = async (): Promise<{ path: string }> => {
  const response = await fetch(`${API_BASE_URL}/api/projects/select-dir`, {
    method: 'POST',
  });
  if (!response.ok) {
    let detail = 'Failed to pick directory';
    try {
      const data = await response.json();
      if (data?.detail) detail = data.detail;
    } catch {
      // ignore parsing errors
    }
    throw new Error(detail);
  }
  return response.json();
};

export const startWorkflow = async (workflowId: string): Promise<any> => {
  const response = await fetch(`${API_BASE_URL}/api/workflows/${workflowId}/start`, {
    method: 'POST',
  });
  if (!response.ok) throw new Error('Failed to start workflow');
  return response.json();
};

export const pauseWorkflow = async (workflowId: string): Promise<any> => {
  const response = await fetch(`${API_BASE_URL}/api/workflows/${workflowId}/pause`, {
    method: 'POST',
  });
  if (!response.ok) throw new Error('Failed to pause workflow');
  return response.json();
};

export const resumeWorkflow = async (workflowId: string): Promise<any> => {
  const response = await fetch(`${API_BASE_URL}/api/workflows/${workflowId}/resume`, {
    method: 'POST',
  });
  if (!response.ok) throw new Error('Failed to resume workflow');
  return response.json();
};

export const restartWorkflow = async (workflowId: string): Promise<any> => {
  const response = await fetch(`${API_BASE_URL}/api/workflows/${workflowId}/restart`, {
    method: 'POST',
  });
  if (!response.ok) throw new Error('Failed to restart workflow');
  return response.json();
};

export const deleteProject = async (workflowId: string): Promise<any> => {
  const response = await fetch(`${API_BASE_URL}/api/projects/${workflowId}`, {
    method: 'DELETE',
  });
  if (!response.ok) throw new Error('Failed to delete project');
  return response.json();
};

export const getWorkflowStatus = async (workflowId: string): Promise<any> => {
  const response = await fetch(`${API_BASE_URL}/api/workflows/${workflowId}/status`);
  if (!response.ok) throw new Error('Failed to fetch workflow status');
  return response.json();
};

export const getWorkflowResults = async (workflowId: string): Promise<any> => {
  const response = await fetch(`${API_BASE_URL}/api/workflows/${workflowId}/results`);
  if (!response.ok) throw new Error('Failed to fetch workflow results');
  return response.json();
};

export const resolveConflict = async (
  workflowId: string,
  payload: { task_id: string; selected_index: number }
): Promise<any> => {
  const response = await fetch(`${API_BASE_URL}/api/workflows/${workflowId}/resolve`, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(payload),
  });
  if (!response.ok) throw new Error('Failed to resolve conflict');
  return response.json();
};

// ========== Error Log APIs ==========

export interface ErrorLog {
  timestamp: string;
  level: string;
  logger: string;
  message: string;
  context?: Record<string, any>;
  exception?: {
    type: string;
    message: string;
    traceback: string[];
  };
}

export interface ErrorLogResponse {
  total: number;
  filters: {
    level?: string;
    logger?: string;
    keyword?: string;
    days: number;
  };
  errors: ErrorLog[];
}

export interface ErrorSummary {
  total_errors: number;
  total_warnings: number;
  total_critical: number;
  by_logger: Record<string, number>;
  recent_errors: ErrorLog[];
  period_days: number;
}

export const getErrorLogs = async (params?: {
  level?: string;
  logger?: string;
  keyword?: string;
  days?: number;
  limit?: number;
}): Promise<ErrorLogResponse> => {
  const queryParams = new URLSearchParams();
  if (params?.level) queryParams.append('level', params.level);
  if (params?.logger) queryParams.append('logger', params.logger);
  if (params?.keyword) queryParams.append('keyword', params.keyword);
  if (params?.days) queryParams.append('days', params.days.toString());
  if (params?.limit) queryParams.append('limit', params.limit.toString());
  
  const response = await fetch(`${API_BASE_URL}/api/errors?${queryParams.toString()}`);
  if (!response.ok) throw new Error('Failed to fetch error logs');
  return response.json();
};

export const getErrorSummary = async (days: number = 7): Promise<ErrorSummary> => {
  const response = await fetch(`${API_BASE_URL}/api/errors/summary?days=${days}`);
  if (!response.ok) throw new Error('Failed to fetch error summary');
  return response.json();
};

export const cleanupErrorLogs = async (days: number = 7): Promise<{ deleted_files: number; retention_days: number; message: string }> => {
  const response = await fetch(`${API_BASE_URL}/api/errors/cleanup?days=${days}`, {
    method: 'DELETE',
  });
  if (!response.ok) throw new Error('Failed to cleanup error logs');
  return response.json();
};

export const downloadErrorLogs = async (days: number = 7): Promise<Blob> => {
  const response = await fetch(`${API_BASE_URL}/api/errors/download?days=${days}`);
  if (!response.ok) throw new Error('Failed to download error logs');
  return response.blob();
};
