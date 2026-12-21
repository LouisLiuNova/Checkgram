import type { NavMenu, NavMenuItems } from '~/types/nav'

export const navMenu: NavMenu[] = [
  {
    heading: '日常运维',
    items: [
      {
        title: '总览',
        icon: 'i-lucide-layout-dashboard',
        link: '/',
      },
      {
        title: '工作流',
        icon: 'i-lucide-git-branch',
        link: '/workflows',
      },
      {
        title: '执行历史',
        icon: 'i-lucide-history',
        link: '/runs',
      },
    ],
  },
  {
    heading: '连接与设置',
    items: [
      {
        title: 'Telegram 账号',
        icon: 'i-lucide-users',
        link: '/accounts',
      },
      {
        title: '系统设置',
        icon: 'i-lucide-settings',
        link: '/settings',
      },
    ],
  },
]

export const navMenuBottom: NavMenuItems = []
