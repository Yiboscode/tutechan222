<script setup lang="ts">
/** Classic sidebar layout adapted from Yudao Layout/useRenderLayout (MIT), upstream 09932226. */
import { computed, onMounted, onUnmounted, ref, watch } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import {
  Bell, Box, Briefcase, Calendar, Close, Collection, Connection, Document, Expand,
  Fold, Grid, House, OfficeBuilding, Search, Setting, ShoppingBag, Tickets, Van, User, Wallet
} from '@element-plus/icons-vue'
import { actor, availableGroups, cityScope, linkFor, role, roles, scoped, sourceFor, store, revision } from '../runtime.ts'
import { cities } from '../model.ts'

const router = useRouter()
const route = useRoute()
const collapse = ref(false)
const commandOpen = ref(false)
const query = ref('')
const menu = ref<HTMLElement>()
const icons = [ShoppingBag, Van, Box, Tickets, Briefcase, Wallet, Connection, OfficeBuilding, Calendar, User, Document, Collection, Setting]
const iconMap = { shop: ShoppingBag, truck: Van, box: Box, office: OfficeBuilding, finance: Wallet, user: User, settings: Setting, tickets: Tickets, document: Document, connection: Connection }
const current = computed(() => typeof route.params.slug === 'string' ? store.registry.get(route.params.slug) : undefined)
const group = computed(() => current.value ? sourceFor(current.value.slug) : undefined)
const live = computed(() => route.path === '/work')
const tabs = ref([{ path: '/', title: '工作台' }])
const allLinks = computed(() => availableGroups.value.flatMap(section => section.resources.map(item => ({ ...item, group: section.title }))))
const filtered = computed(() => {
  const keyword = query.value.toLowerCase().trim()
  return (keyword ? allLinks.value.filter(item => (item.title + item.group + item.slug).toLowerCase().includes(keyword)) : allLinks.value).slice(0, 18)
})
const pending = computed(() => {
  revision.value
  const pool = availableGroups.value.flatMap(section => section.resources)
  const selected = pool.filter(item => /审批|入驻|待办|售后/.test(item.title)).slice(0, 12)
  return selected.flatMap(item => scoped(store.rows(item.slug))
    .filter(row => /^待(审核|审批|处理|补件)/.test(row.status))
    .slice(0, 2).map(row => ({ item, row }))).slice(0, 7)
})

watch(() => route.path, () => {
  const label = live.value ? '移动协同' : current.value?.title || '工作台'
  document.title = label + ' · 澧沄臻品'
  if (!tabs.value.some(tab => tab.path === route.path)) tabs.value.push({ path: route.path, title: label })
}, { immediate: true })

function closeTab(path: string) {
  const index = tabs.value.findIndex(tab => tab.path === path)
  if (index < 1) return
  if (route.path === path) void router.push(tabs.value[Math.max(0, index - 1)].path)
  tabs.value.splice(index, 1)
}

function openCommand() {
  query.value = ''
  commandOpen.value = true
}

function jump(slug: string) {
  commandOpen.value = false
  void router.push(linkFor(slug))
}

function switchRole(command: unknown) {
  const selected = roles.find(item => item === command)
  if (selected) role.value = selected
}

function shortcut(event: KeyboardEvent) {
  if ((event.ctrlKey || event.metaKey) && event.key.toLowerCase() === 'k') {
    event.preventDefault()
    openCommand()
  }
}

onMounted(() => window.addEventListener('keydown', shortcut))
onUnmounted(() => window.removeEventListener('keydown', shortcut))
</script>

<template>
  <div class="v-layout v-layout__classic" :class="{ 'sidebar-collapsed': collapse }">
    <aside class="sidebar">
      <RouterLink class="brand" to="/">
        <span class="brand-mark"><el-icon><OfficeBuilding /></el-icon></span>
        <span v-if="!collapse"><strong>澧沄臻品</strong><small>经营管理后台</small></span>
      </RouterLink>
      <el-scrollbar class="sidebar-scroll">
        <nav ref="menu" aria-label="后台导航">
          <el-menu router :default-active="route.path" :collapse="collapse" :collapse-transition="false"
            :default-openeds="group ? [group.key] : []" :unique-opened="true">
            <el-menu-item index="/"><el-icon><House /></el-icon><template #title>工作台</template></el-menu-item>
            <el-menu-item index="/work"><el-icon><Connection /></el-icon><template #title>移动协同</template></el-menu-item>
            <el-sub-menu v-for="(section, index) in availableGroups" :key="section.key" :index="section.key">
              <template #title>
                <el-icon><component :is="iconMap[section.icon as keyof typeof iconMap] || icons[index % icons.length] || Grid" /></el-icon>
                <span>{{ section.title }}</span>
              </template>
              <el-menu-item v-for="item in section.resources" :key="item.slug" :index="linkFor(item.slug)">
                {{ item.title }}
              </el-menu-item>
            </el-sub-menu>
          </el-menu>
        </nav>
      </el-scrollbar>
      <div v-if="!collapse" class="sidebar-foot"><i></i><span>{{live?'业务服务 · 移动协同':'本地模拟环境'}}</span></div>
    </aside>
    <main class="v-layout-content shell-main">
      <header class="tool-header">
        <div class="toolbar-leading">
          <el-button text class="header-icon" aria-label="切换侧边菜单" @click="collapse = !collapse">
            <el-icon><component :is="collapse ? Expand : Fold" /></el-icon>
          </el-button>
          <el-breadcrumb separator="/">
            <el-breadcrumb-item :to="{ path:'/' }">工作台</el-breadcrumb-item>
            <el-breadcrumb-item v-if="live">移动协同</el-breadcrumb-item>
            <el-breadcrumb-item v-if="group">{{ group.title }}</el-breadcrumb-item>
            <el-breadcrumb-item v-if="current">{{ current.title }}</el-breadcrumb-item>
          </el-breadcrumb>
        </div>
        <el-tag v-if="live" effect="plain">与小程序共用岗位账号</el-tag>
        <div v-else class="toolbar-actions">
          <button class="command-trigger" @click="openCommand"><el-icon><Search /></el-icon><span>搜索功能</span><kbd>Ctrl K</kbd></button>
          <el-popover trigger="click" placement="bottom-end" :width="330">
            <template #reference>
              <el-button text class="header-icon" aria-label="待处理消息"><el-badge :is-dot="pending.length > 0"><el-icon><Bell /></el-icon></el-badge></el-button>
            </template>
            <h3 class="popover-heading">待处理事项</h3>
            <el-empty v-if="!pending.length" :image-size="55" description="暂无待处理事项" />
            <button v-for="notice in pending" :key="notice.row.id" class="notice-row"
              @click="router.push({ path:linkFor(notice.item.slug), query:{ record:notice.row.id } })">
              <span>{{ notice.row.title }}</span><small>{{ notice.item.title }} · {{ notice.row.status }}</small>
            </button>
          </el-popover>
          <el-dropdown trigger="click" @command="switchRole">
            <button class="account-menu"><span class="account-avatar">澧</span><span>{{ actor }}</span></button>
            <template #dropdown>
              <el-dropdown-menu>
                <el-dropdown-item v-for="item in roles" :key="item" :command="item">{{ item }}</el-dropdown-item>
              </el-dropdown-menu>
            </template>
          </el-dropdown>
        </div>
      </header>
      <div class="tags-row" aria-label="最近页面">
        <div v-for="tab in tabs" :key="tab.path" class="tab-item" :class="{ selected: tab.path === route.path }">
          <RouterLink :to="tab.path">{{ tab.title }}</RouterLink>
          <button v-if="tab.path !== '/'" :aria-label="'关闭' + tab.title" @click="closeTab(tab.path)"><el-icon><Close /></el-icon></button>
        </div>
        <el-select v-if="!live && role === '城市负责人'" v-model="cityScope" size="small" class="city-scope">
          <el-option v-for="city in cities" :key="city" :value="city" :label="city" />
        </el-select>
      </div>
      <el-scrollbar class="v-layout-content-scrollbar">
        <div class="main-content"><RouterView :key="route.path" /></div>
      </el-scrollbar>
    </main>
    <el-dialog v-model="commandOpen" title="搜索功能" width="min(600px, 92vw)" append-to-body>
      <el-input v-model="query" placeholder="输入功能名，例如水票、合同、结算" autofocus :prefix-icon="Search"
        @keyup.enter="filtered[0] && jump(filtered[0].slug)" />
      <div class="search-results">
        <button v-for="item in filtered" :key="item.slug" class="notice-row" @click="jump(item.slug)">
          {{ item.title }} <small>{{ item.group }}</small>
        </button>
        <el-empty v-if="!filtered.length" :image-size="65" description="未找到匹配功能" />
      </div>
    </el-dialog>
  </div>
</template>
