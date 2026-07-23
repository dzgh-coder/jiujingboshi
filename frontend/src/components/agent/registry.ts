import type { Component } from 'vue'

interface AgentPlugin {
  id: string
  name: string
  icon: string
  description: string
  contextPanel?: Component
  inputEnhancer?: {
    acceptFileTypes?: string[]
    placeholder?: string
    quickPrompts?: string[]
  }
  messageRenderer?: Component
}

const agentRegistry = new Map<string, AgentPlugin>()

// Register the default general Q&A agent
agentRegistry.set('general', {
  id: 'general',
  name: '通用问答',
  icon: '🍷',
  description: '酒类知识全品类问答',
  inputEnhancer: {
    placeholder: '输入你的酒类问题...',
  },
})

export function registerAgent(plugin: AgentPlugin) {
  agentRegistry.set(plugin.id, plugin)
}

export function getAgent(id: string): AgentPlugin | undefined {
  return agentRegistry.get(id)
}

export function getAllAgents(): AgentPlugin[] {
  return Array.from(agentRegistry.values())
}

export type { AgentPlugin }
