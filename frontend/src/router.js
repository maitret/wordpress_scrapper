import { createRouter, createWebHistory } from 'vue-router'
import Dashboard from './views/Dashboard.vue'
import NewScrape from './views/NewScrape.vue'
import JobDetail from './views/JobDetail.vue'

const routes = [
  { path: '/', name: 'dashboard', component: Dashboard },
  { path: '/new', name: 'new-scrape', component: NewScrape },
  { path: '/job/:id', name: 'job-detail', component: JobDetail },
]

const router = createRouter({
  history: createWebHistory(),
  routes,
})

export default router
