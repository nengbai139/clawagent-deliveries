// 订单助手小程序入口（示例项目，全部数据为虚构）
App({
  globalData: {
    // 测试环境 API 域名（由 utils/api.js 读取/硬编码，本文件不参与排障）
    env: 'test',
  },

  onLaunch() {
    // 本地开发无需登录态；仅记录启动
    console.log('[app] launched');
  },
});