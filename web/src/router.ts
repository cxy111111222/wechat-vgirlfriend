import { createRouter, createWebHistory } from 'vue-router'

const router = createRouter({
  history: createWebHistory(),
  routes: [
    {
      path: '/',
      name: 'studio',
      component: () => import('./studio/StudioPage.vue'),
    },
    {
      path: '/studio/:conversationId?',
      name: 'studio-with-id',
      component: () => import('./studio/StudioPage.vue'),
    },
  ],
})

export default router
