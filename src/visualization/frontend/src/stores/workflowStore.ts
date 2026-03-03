import { create } from 'zustand'

interface Agent {
  name: string
  status: 'idle' | 'active' | 'completed' | 'failed'
  last_activity?: string
}

interface Workflow {
  id: string
  project_id: string
  name: string
  description: string
  status: 'created' | 'running' | 'paused' | 'starting' | 'completed' | 'failed'
  progress: number
  tasks_completed: number
  total_tasks: number
  created_at: string
  updated_at?: string
  agents: Agent[]
  files_created?: string[]
  git_branch?: string
  event_log?: any[]
  current_agent?: string
}

interface WorkflowStore {
  workflows: Workflow[]
  activeWorkflow: Workflow | null
  addWorkflow: (workflow: Workflow) => void
  setWorkflows: (workflows: Workflow[]) => void
  updateWorkflow: (id: string, updates: Partial<Workflow>) => void
  deleteWorkflow: (id: string) => void
  setActiveWorkflow: (id: string | null) => void
  clearWorkflows: () => void
}

export const useWorkflowStore = create<WorkflowStore>((set) => ({
  workflows: [],
  activeWorkflow: null,

  addWorkflow: (workflow) =>
    set((state) => ({
      workflows: [...state.workflows, workflow],
      activeWorkflow: state.activeWorkflow || workflow
    })),

  setWorkflows: (workflows) =>
    set((state) => ({
      workflows,
      activeWorkflow: state.activeWorkflow
        ? workflows.find((w) => w.id === state.activeWorkflow?.id) || workflows[0] || null
        : workflows[0] || null
    })),

  updateWorkflow: (id, updates) =>
    set((state) => {
      const updatedWorkflows = state.workflows.map((workflow) =>
        workflow.id === id ? { ...workflow, ...updates, updated_at: new Date().toISOString() } : workflow
      )

      const updatedActiveWorkflow =
        state.activeWorkflow?.id === id
          ? { ...state.activeWorkflow, ...updates, updated_at: new Date().toISOString() }
          : state.activeWorkflow

      return {
        workflows: updatedWorkflows,
        activeWorkflow: updatedActiveWorkflow
      }
    }),

  deleteWorkflow: (id) =>
    set((state) => {
      const filteredWorkflows = state.workflows.filter((workflow) => workflow.id !== id)
      const newActiveWorkflow =
        state.activeWorkflow?.id === id
          ? filteredWorkflows[0] || null
          : state.activeWorkflow

      return {
        workflows: filteredWorkflows,
        activeWorkflow: newActiveWorkflow
      }
    }),

  setActiveWorkflow: (id) =>
    set((state) => ({
      activeWorkflow: id ? state.workflows.find((workflow) => workflow.id === id) || null : null
    })),

  clearWorkflows: () =>
    set({
      workflows: [],
      activeWorkflow: null
    })
}))
