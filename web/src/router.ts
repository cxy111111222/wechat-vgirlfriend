import { createRouter, createWebHistory } from 'vue-router'

const router = createRouter({
  history: createWebHistory(),
  routes: [
    {
      path: '/',
      name: 'scene',
      component: () => import('./pages/ScenePage.vue'),
    },
    {
      path: '/studio/:conversationId?',
      name: 'studio',
      component: () => import('./studio/StudioPage.vue'),
    },
  ],
})

export default router
