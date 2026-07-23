<template>
  <div class="admin-page">
    <NavBar />
    <div class="admin-layout">
      <aside class="admin-sidebar">
        <router-link to="/admin/knowledge" class="sidebar-link" active-class="sidebar-link--active">知识库管理</router-link>
        <router-link to="/admin/scrape" class="sidebar-link" active-class="sidebar-link--active">网页抓取</router-link>
        <router-link to="/admin/audit" class="sidebar-link" active-class="sidebar-link--active">审核队列</router-link>
        <router-link to="/admin/analytics" class="sidebar-link" active-class="sidebar-link--active">统计分析</router-link>
        <router-link to="/admin/agents" class="sidebar-link" active-class="sidebar-link--active">Agent 管理</router-link>
        <router-link to="/chat" class="sidebar-link sidebar-link--back">返回问答</router-link>
      </aside>
      <main class="admin-main">
        <div class="agents-page-content">
          <div class="coming-soon-icon">🤖</div>
          <h1>Agent 功能即将上线</h1>
          <p class="coming-subtitle">我们正在开发以下智能 Agent 功能，敬请期待</p>

          <div class="planned-agents">
            <div class="planned-agent-card">
              <span class="agent-emoji">🍸</span>
              <h3>鸡尾酒查询</h3>
              <p>智能推荐鸡尾酒配方，根据食材推荐搭配方案</p>
            </div>
            <div class="planned-agent-card">
              <span class="agent-emoji">📖</span>
              <h3>引用推荐</h3>
              <p>自动为回答匹配最相关的知识引用来源</p>
            </div>
            <div class="planned-agent-card">
              <span class="agent-emoji">🎨</span>
              <h3>创意酒单</h3>
              <p>根据场合、口味偏好生成个性化酒单方案</p>
            </div>
          </div>

          <p class="coming-footer">敬请期待</p>
        </div>
      </main>
    </div>
  </div>
</template>

<script setup lang="ts">
import NavBar from '../../components/common/NavBar.vue'
</script>

<style scoped>
.admin-page {
  min-height: 100vh;
  background: #fafaf5;
}

.admin-layout {
  display: flex;
}

.admin-sidebar {
  width: 200px;
  background: #fff;
  border-right: 1px solid #e8dfd3;
  padding: 16px 0;
  min-height: calc(100vh - 56px);
  display: flex;
  flex-direction: column;
  gap: 2px;
}

.sidebar-link {
  padding: 10px 20px;
  text-decoration: none;
  color: #2C1810;
  font-size: 0.9rem;
  transition: all 0.15s;
  border-left: 3px solid transparent;
}

.sidebar-link:hover {
  background: #f5f0ea;
}

.sidebar-link--active {
  background: rgba(139, 69, 19, 0.08);
  border-left-color: #8B4513;
  color: #8B4513;
  font-weight: 600;
}

.sidebar-link--back {
  margin-top: auto;
  color: #888;
  font-size: 0.85rem;
}

.admin-main {
  flex: 1;
  padding: 24px;
  overflow-x: auto;
  display: flex;
  align-items: center;
  justify-content: center;
}

.agents-page-content {
  text-align: center;
  max-width: 700px;
}

.coming-soon-icon {
  font-size: 4rem;
  animation: float 3s ease-in-out infinite;
  margin-bottom: 16px;
}

@keyframes float {
  0%, 100% { transform: translateY(0); }
  50% { transform: translateY(-10px); }
}

.agents-page-content h1 {
  margin: 0 0 8px;
  font-size: 1.6rem;
  color: #722F37;
}

.coming-subtitle {
  color: #888;
  margin: 0 0 32px;
}

.planned-agents {
  display: grid;
  grid-template-columns: repeat(3, 1fr);
  gap: 16px;
  margin-bottom: 32px;
}

@media (max-width: 700px) {
  .planned-agents {
    grid-template-columns: 1fr;
  }
}

.planned-agent-card {
  background: #fff;
  border: 1px solid #e8dfd3;
  border-radius: 12px;
  padding: 24px 16px;
  text-align: center;
  transition: border-color 0.2s, box-shadow 0.2s;
}

.planned-agent-card:hover {
  border-color: #D4A574;
  box-shadow: 0 2px 12px rgba(44, 24, 16, 0.06);
}

.agent-emoji {
  font-size: 2rem;
  display: block;
  margin-bottom: 8px;
}

.planned-agent-card h3 {
  margin: 0 0 6px;
  font-size: 0.95rem;
  color: #2C1810;
}

.planned-agent-card p {
  margin: 0;
  font-size: 0.8rem;
  color: #888;
  line-height: 1.5;
}

.coming-footer {
  color: #aaa;
  font-size: 0.9rem;
  animation: pulse 2s ease-in-out infinite;
}

@keyframes pulse {
  0%, 100% { opacity: 0.5; }
  50% { opacity: 1; }
}
</style>
