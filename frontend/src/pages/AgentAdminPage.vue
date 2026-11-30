<script setup lang="ts">
import { computed, onMounted, ref } from "vue";
import { useRoute } from "vue-router";

import {
  UiAlert,
  UiButton,
  UiErrorState,
  UiLoadingState,
  UiPanel,
  UiStatusBadge,
  UiTabs,
} from "../design-system";
import { agentApi } from "../features/agent/api";
import { riskLevelLabel } from "../features/agent/format";
import type {
  AgentMcpConnection,
  AgentMcpTest,
  AgentProfile,
  AgentSkill,
  ToolManifest,
} from "../features/agent/types";
import ProjectTabs from "../features/studio/components/ProjectTabs.vue";
import StudioPageHeader from "../features/studio/components/StudioPageHeader.vue";
import { errorMessage } from "../features/studio/format";

const route = useRoute();
const projectId = computed(() => String(route.params.projectId ?? ""));
const activeTab = ref("profiles");
const loading = ref(true);
const loadError = ref("");
const actionError = ref("");
const profiles = ref<AgentProfile[]>([]);
const tools = ref<ToolManifest[]>([]);
const skills = ref<AgentSkill[]>([]);
const connections = ref<AgentMcpConnection[]>([]);
const testingConnectionId = ref("");
const mcpResults = ref<Record<string, AgentMcpTest>>({});
const tabs = [
  { id: "profiles", label: "工作模式" },
  { id: "tools", label: "操作" },
  { id: "skills", label: "创作技能" },
  { id: "mcp", label: "MCP" },
];

async function load() {
  loading.value = true;
  loadError.value = "";
  try {
    const [profileData, toolData, skillData, connectionData] = await Promise.all([
      agentApi.listProfiles(),
      agentApi.listTools(),
      agentApi.listSkills(),
      agentApi.listMcpConnections(projectId.value || undefined),
    ]);
    profiles.value = profileData;
    tools.value = toolData;
    skills.value = skillData;
    connections.value = connectionData;
  } catch (cause) {
    loadError.value = errorMessage(cause);
  } finally {
    loading.value = false;
  }
}

async function testConnection(connection: AgentMcpConnection) {
  testingConnectionId.value = connection.id;
  actionError.value = "";
  try {
    mcpResults.value = {
      ...mcpResults.value,
      [connection.id]: await agentApi.testMcpConnection(connection.id),
    };
    connections.value = await agentApi.listMcpConnections(projectId.value || undefined);
  } catch (cause) {
    actionError.value = errorMessage(cause);
  } finally {
    testingConnectionId.value = "";
  }
}

function mcpResult(connectionId: string): AgentMcpTest | null {
  return mcpResults.value[connectionId] ?? null;
}

onMounted(load);
</script>

<template>
  <section>
    <div class="breadcrumb-row">
      <RouterLink :to="{ name: 'project-detail', params: { projectId } }">
        ← 返回项目概览
      </RouterLink>
      <ProjectTabs :project-id="projectId" />
    </div>

    <StudioPageHeader
      eyebrow="ADVANCED / AI DIAGNOSTICS"
      title="AI 运行诊断"
      description="查看真实工作模式、可用操作、版本化创作技能和白名单 MCP 连接；该页面属于高级诊断，不作为日常创作入口。"
    />

    <UiAlert
      v-if="profiles.length && !profiles.some((profile) => profile.provider_configured)"
      tone="warning"
      title="文本模型未配置"
      message="管理界面不会创建替代模型的 Mock。真实 Agent 验收需要通过环境变量或密钥系统注入文本模型凭据。"
    />
    <UiAlert v-if="actionError" tone="error" title="操作未完成" :message="actionError" closable />
    <UiLoadingState v-if="loading" title="正在读取 AI 运行诊断" />
    <UiErrorState v-else-if="loadError" title="运行诊断加载失败" :description="loadError">
      <UiButton variant="secondary" @click="load">重新加载</UiButton>
    </UiErrorState>

    <UiTabs v-else v-model="activeTab" :tabs="tabs" aria-label="AI 运行诊断">
      <div v-if="activeTab === 'profiles'" class="agent-admin-grid">
        <UiPanel
          v-for="profile in profiles"
          :key="profile.slug"
          :title="profile.name"
          :eyebrow="`${profile.slug} · v${profile.version}`"
        >
          <p>{{ profile.description }}</p>
          <div class="agent-admin-tags">
            <UiStatusBadge
              :tone="profile.provider_configured ? 'success' : 'warning'"
              :label="profile.provider_configured ? '文本模型已配置' : '文本模型未配置'"
            />
            <UiStatusBadge tone="neutral" :label="`${profile.tool_scope.length} 项操作`" />
            <UiStatusBadge tone="neutral" :label="`${profile.skill_allowlist.length} 项创作技能`" />
            <UiStatusBadge
              tone="info"
              :label="profile.supported_production_types.join(' / ') || '仅只读'"
            />
          </div>
          <p class="agent-admin-caption">{{ profile.capability_policy }}</p>
          <h3>允许的操作</h3>
          <code v-for="tool in profile.tool_scope" :key="tool">{{ tool }}</code>
          <h3>模型策略</h3>
          <pre class="agent-admin-json">{{ JSON.stringify(profile.model_policy, null, 2) }}</pre>
        </UiPanel>
      </div>

      <div v-else-if="activeTab === 'tools'" class="agent-admin-grid">
        <UiPanel
          v-for="tool in tools"
          :key="`${tool.tool_id}:${tool.version}`"
          :title="tool.name"
          :eyebrow="`${tool.tool_id} · v${tool.version}`"
        >
          <p>{{ tool.description }}</p>
          <div class="agent-admin-tags">
            <UiStatusBadge tone="neutral" :label="tool.category" />
            <UiStatusBadge
              :tone="tool.approval_policy === 'always' ? 'warning' : 'success'"
              :label="tool.approval_policy === 'always' ? '审批' : '直接执行'"
            />
            <UiStatusBadge tone="info" :label="tool.execution_mode" />
          </div>
          <dl class="agent-admin-facts">
            <div>
              <dt>风险</dt>
              <dd>{{ riskLevelLabel(tool.risk_level) }}</dd>
            </div>
            <div>
              <dt>超时</dt>
              <dd>{{ tool.timeout_seconds }}s</dd>
            </div>
            <div>
              <dt>幂等策略</dt>
              <dd>{{ tool.idempotency }}</dd>
            </div>
          </dl>
          <details>
            <summary>参数约定</summary>
            <pre class="agent-admin-json">{{ JSON.stringify(tool.input_schema, null, 2) }}</pre>
          </details>
        </UiPanel>
      </div>

      <div v-else-if="activeTab === 'skills'" class="agent-admin-grid">
        <UiPanel
          v-for="skill in skills"
          :key="`${skill.skill_id}:${skill.version}`"
          :title="skill.name"
          :eyebrow="`${skill.skill_id} · ${skill.version}`"
        >
          <p>{{ skill.summary }}</p>
          <dl class="agent-admin-facts">
            <div>
              <dt>来源</dt>
              <dd>{{ skill.source }}</dd>
            </div>
            <div>
              <dt>许可证</dt>
              <dd>{{ skill.license }}</dd>
            </div>
          </dl>
          <h3>依赖操作</h3>
          <code v-for="tool in skill.required_tool_ids" :key="tool">{{ tool }}</code>
          <h3>References</h3>
          <code v-for="reference in skill.references" :key="reference">{{ reference }}</code>
          <p class="agent-admin-digest">SHA-256 {{ skill.content_digest }}</p>
        </UiPanel>
      </div>

      <div v-else class="agent-admin-grid">
        <UiPanel
          v-for="connection in connections"
          :key="connection.id"
          :title="connection.name"
          :eyebrow="`${connection.transport} · ${connection.status}`"
        >
          <p class="agent-admin-ref">{{ connection.server_ref }}</p>
          <div class="agent-admin-tags">
            <UiStatusBadge
              :tone="connection.status === 'enabled' ? 'success' : 'danger'"
              :label="connection.status"
            />
            <UiStatusBadge
              tone="neutral"
              :label="`${connection.allowed_tools.length} 项允许操作`"
            />
          </div>
          <code v-for="tool in connection.allowed_tools" :key="tool">{{ tool }}</code>
          <UiButton
            size="sm"
            :loading="testingConnectionId === connection.id"
            @click="testConnection(connection)"
          >
            测试发现与调用
          </UiButton>
          <UiAlert
            v-if="mcpResult(connection.id)"
            :tone="mcpResult(connection.id)?.connected ? 'success' : 'error'"
            :title="mcpResult(connection.id)?.connected ? 'MCP 连接通过' : 'MCP 连接失败'"
            :message="mcpResult(connection.id)?.error_summary || ''"
          />
          <pre v-if="mcpResult(connection.id)?.call_result" class="agent-admin-json">{{
            JSON.stringify(mcpResult(connection.id)?.call_result, null, 2)
          }}</pre>
        </UiPanel>
      </div>
    </UiTabs>
  </section>
</template>

<style scoped>
.agent-admin-grid {
  display: grid;
  grid-template-columns: repeat(auto-fit, minmax(280px, 1fr));
  gap: var(--space-md);
  margin-top: var(--space-lg);
}

.agent-admin-tags {
  display: flex;
  flex-wrap: wrap;
  gap: var(--space-xs);
  margin: var(--space-sm) 0;
}

.agent-admin-caption {
  color: var(--color-text-tertiary);
  font-size: var(--text-xs);
}

.agent-admin-grid code {
  display: block;
  margin: 4px 0;
  padding: 5px 7px;
  border: 1px solid var(--color-border-subtle);
  border-radius: var(--radius-sm);
  color: var(--color-text-secondary);
  background: var(--color-bg-deep);
  font: 0.72rem/1.4 var(--font-mono);
  overflow-wrap: anywhere;
}

.agent-admin-facts {
  display: grid;
  grid-template-columns: repeat(auto-fit, minmax(100px, 1fr));
  gap: var(--space-sm);
}

.agent-admin-facts div {
  padding: var(--space-sm);
  border-radius: var(--radius-sm);
  background: var(--color-surface-raised);
}

.agent-admin-facts dt,
.agent-admin-digest,
.agent-admin-ref {
  color: var(--color-text-tertiary);
  font-size: var(--text-xs);
}

.agent-admin-facts dd {
  margin: 3px 0 0;
}

.agent-admin-json {
  max-height: 320px;
  overflow: auto;
  padding: var(--space-sm);
  border: 1px solid var(--color-border-subtle);
  border-radius: var(--radius-sm);
  color: var(--color-text-secondary);
  background: var(--color-bg-deep);
  font: 0.72rem/1.45 var(--font-mono);
  white-space: pre-wrap;
}

summary {
  margin-top: var(--space-sm);
  color: var(--color-text-secondary);
  cursor: pointer;
}
</style>
