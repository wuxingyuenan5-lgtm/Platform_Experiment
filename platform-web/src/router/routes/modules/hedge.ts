import type { AppRouteModule } from '@/router/types';
import { LAYOUT } from '@/router/constant';
import { RoleEnum } from '@/enums/roleEnum';

const hedge: AppRouteModule = {
  path: '/hedge-board',
  name: 'HedgeBoard',
  component: LAYOUT,
  redirect: '/hedge-board/macro',
  meta: {
    title: '\u5bf9\u51b2\u57fa\u91d1\u770b\u677f',
    icon: 'ant-design:fund-projection-screen-outlined',
    orderNo: 30,
    roles: [RoleEnum.ADMIN, RoleEnum.EMPLOYEE],
  },
  children: [
    {
      path: 'macro',
      name: 'HedgeMacroBoard',
      beforeEnter: (to) =>
        to.query.view === 'tools'
          ? { path: '/hedge-board/trading-tools', query: { category: 'macro' } }
          : true,
      component: () => import('@/views/hedgeBoard/macro/index.vue'),
      meta: {
        title: '\u5b8f\u89c2',
        icon: 'ant-design:global-outlined',
        roles: [RoleEnum.ADMIN, RoleEnum.EMPLOYEE],
        hedgeCategory: 'macro',
        reuseOnQueryChange: true,
        ignoreKeepAlive: true,
      },
    },
    {
      path: 'gold',
      name: 'HedgeGoldBoard',
      beforeEnter: (to) =>
        to.query.view === 'tools'
          ? { path: '/hedge-board/trading-tools', query: { category: 'metal' } }
          : true,
      component: () => import('@/views/hedgeBoard/index.vue'),
      meta: {
        title: '\u5546\u54c1',
        icon: 'ant-design:gold-outlined',
        roles: [RoleEnum.ADMIN, RoleEnum.EMPLOYEE],
        hedgeCategory: 'gold',
        reuseOnQueryChange: true,
        ignoreKeepAlive: true,
      },
    },
    {
      path: 'crypto',
      name: 'HedgeCryptoBoard',
      beforeEnter: (to) =>
        to.query.view === 'tools'
          ? { path: '/hedge-board/trading-tools', query: { category: 'crypto' } }
          : true,
      component: () => import('@/views/hedgeBoard/index.vue'),
      meta: {
        title: '\u52a0\u5bc6',
        icon: 'ant-design:cloud-outlined',
        roles: [RoleEnum.ADMIN, RoleEnum.EMPLOYEE],
        hedgeCategory: 'crypto',
        reuseOnQueryChange: true,
        ignoreKeepAlive: true,
      },
    },
    {
      path: 'us',
      name: 'HedgeUsBoard',
      component: () => import('@/views/hedgeBoard/index.vue'),
      meta: {
        title: '\u7f8e\u80a1',
        icon: 'ant-design:stock-outlined',
        roles: [RoleEnum.ADMIN, RoleEnum.EMPLOYEE],
        hedgeCategory: 'us',
        reuseOnQueryChange: true,
        ignoreKeepAlive: true,
      },
    },
    {
      path: 'a-share',
      name: 'HedgeAShareBoard',
      component: () => import('@/views/hedgeBoard/aShare/index.vue'),
      meta: {
        title: 'A\u80a1',
        icon: 'ant-design:bar-chart-outlined',
        roles: [RoleEnum.ADMIN, RoleEnum.EMPLOYEE],
        hedgeCategory: 'aShare',
        reuseOnQueryChange: true,
        ignoreKeepAlive: true,
      },
    },
    {
      path: 'global',
      name: 'HedgeGlobalBoard',
      redirect: (to) => ({ path: '/hedge-board/macro', query: { ...to.query, view: 'global' } }),
      meta: {
        title: '全球市场',
        hideMenu: true,
        roles: [RoleEnum.ADMIN, RoleEnum.EMPLOYEE],
      },
    },
    {
      path: 'trading-tools',
      name: 'HedgeTradingTools',
      component: () => import('@/views/hedgeBoard/tradingTools/index.vue'),
      meta: {
        title: '工具库',
        icon: 'ant-design:link-outlined',
        roles: [RoleEnum.ADMIN, RoleEnum.EMPLOYEE],
        ignoreKeepAlive: true,
      },
    },
    {
      path: 'trading-tools/:category(macro|equity|crypto|metal|quant|general)',
      name: 'HedgeTradingToolsLegacy',
      redirect: (to) => ({
        path: '/hedge-board/trading-tools',
        query: { ...to.query, category: String(to.params.category) },
      }),
      meta: {
        title: '工具库',
        hideMenu: true,
        roles: [RoleEnum.ADMIN, RoleEnum.EMPLOYEE],
      },
    },
  ],
};

export default hedge;
