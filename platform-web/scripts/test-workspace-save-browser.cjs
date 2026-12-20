const assert = require('node:assert/strict');
const fs = require('node:fs');
const http = require('node:http');
const path = require('node:path');
const { parse, compileScript, compileStyle } = require('@vue/compiler-sfc');
const ts = require('typescript');
const { chromium } = require('@playwright/test');

function compile(fileName) {
  const file = path.join(__dirname, '../src/views/dashboard/workspace', fileName);
  const { descriptor } = parse(fs.readFileSync(file, 'utf8'));
  const id = 'data-v-' + path.basename(fileName, '.vue').toLowerCase();
  const compiled = compileScript(descriptor, { id, inlineTemplate: true });
  const code = ts.transpileModule(compiled.content, {
    compilerOptions: { module: ts.ModuleKind.CommonJS, target: ts.ScriptTarget.ES2022 },
  }).outputText;
  const style = compileStyle({ id, source: descriptor.styles[0].content, scoped: true }).code;
  return { code: code + '\nexports.default.__scopeId=' + JSON.stringify(id), style };
}

async function main() {
  const vueCode = fs.readFileSync(require.resolve('vue/dist/vue.global.prod.js'));
  const workspace = compile('PersonalWorkspace.vue');
  const comparison = compile('SeriesComparison.vue');
  const html = `<style>*{box-sizing:border-box}${workspace.style}${comparison.style}</style>
  <div id="app"></div><script src="/vue.js"></script><script>
    window.requests = [];
    window.seriesLoads = [];
    const initial = {rowVersion: 0, items: [
      {id:'a',type:'chart',title:'A',seriesA:'x',width:1},
      {id:'b',type:'chart',title:'B',seriesA:'y',width:1}
    ]};
    const dependencies = {
      vue: Vue,
      '@/store/modules/user': {useUserStore: () => ({getUserInfo:{userId:'test'},getAuthentication:{permissions:['research.read']}})},
      '@/access/userAccess': {hasPermission: () => true},
      '@/api/workspace': {
        loadWorkspace: async () => JSON.parse(localStorage.getItem('layout') || JSON.stringify(initial)),
        loadSeriesCatalog: async () => [{id:'x',group:'macro',name:'测试指标',unit:'点'}],
        loadChartSeries: async (id) => {
          window.seriesLoads.push(id);
          return {id, name:'测试指标', unit:'点', observations:Array.from({length:201}, (_, i) => ({
            date:new Date(Date.UTC(2026,0,i+1)).toISOString().slice(0,10), value:i,
          }))};
        },
        saveWorkspace: (kind, items, rowVersion) => new Promise(resolve => {
          window.requests.push({items:structuredClone(items),rowVersion,resolve});
        })
      },
      './moduleCatalog': {moduleCatalog: () => []},
      './seriesQuality': {seriesGroup: String, seriesGaps: () => '', seriesFrequency: () => '',
        seriesChoices: rows => new Map(rows.map(s => [s.id, {title:s.name, label:s.name}]))},
      '@/utils/chartSources': {groupChartSources: () => []},
      'vue-router': {useRouter: () => ({resolve: () => ({matched:[]})})},
      '@/access/routeAccess': {canAccessMatchedRoute: () => true},
    };
    const resolve = (name) => {
      if (name in dependencies) return dependencies[name];
      if (name.endsWith('.vue')) return {render(){return null}};
      throw new Error('Missing dependency: '+name);
    };
    const series = {exports:{}}, mod = {exports:{}};
    new Function('require','module','exports',${JSON.stringify(
      comparison.code,
    )})(resolve,series,series.exports);
    dependencies['./SeriesComparison.vue'] = series.exports;
    new Function('require','module','exports',${JSON.stringify(
      workspace.code,
    )})(resolve,mod,mod.exports);
    window.ack = (index) => {
      const r = window.requests[index];
      const response = {items:r.items,rowVersion:r.rowVersion+1};
      localStorage.setItem('layout',JSON.stringify(response));
      r.resolve(response);
    };
    Vue.createApp(mod.exports.default).mount('#app');
  </script>`;
  const server = http.createServer((request, response) => {
    response.setHeader(
      'Content-Type',
      request.url === '/vue.js' ? 'text/javascript' : 'text/html; charset=utf-8',
    );
    response.end(request.url === '/vue.js' ? vueCode : html);
  });
  await new Promise((resolve) => server.listen(0, '127.0.0.1', resolve));
  let browser;
  try {
    browser = await chromium.launch({ headless: true });
    const page = await browser.newPage();
    const errors = [];
    page.on('pageerror', (error) => errors.push(error.message));
    await page.goto(`http://127.0.0.1:${server.address().port}`);
    await page.getByRole('heading', { name: 'A', exact: true }).waitFor();
    await page.getByRole('button', { name: '保存布局', exact: true }).click();
    await page.getByRole('button', { name: '移除', exact: true }).first().click();
    await page.evaluate(() => window.ack(0));
    await page.getByRole('status').filter({ hasText: '后续修改尚未保存' }).waitFor();
    assert.equal(await page.getByRole('heading', { name: 'A', exact: true }).count(), 0);
    assert.equal(await page.getByRole('heading', { name: 'B', exact: true }).count(), 1);
    await page.getByRole('button', { name: '保存布局', exact: true }).click();
    assert.equal(await page.evaluate(() => window.requests[1].rowVersion), 1);
    await page.evaluate(() => window.ack(1));
    await page.getByRole('status').filter({ hasText: '已保存到当前账号' }).waitFor();
    await page.reload();
    await page.getByRole('heading', { name: 'B', exact: true }).waitFor();
    assert.equal(await page.getByRole('heading', { name: 'A', exact: true }).count(), 0);
    await page.getByRole('button', { name: '自由图表', exact: true }).click();
    const form = page.locator('form');
    await form.getByLabel('数据A').selectOption('x');
    await form.getByLabel('形式').selectOption('table');
    await form.getByRole('button', { name: '预览' }).click();
    const rows = form.locator('tbody tr');
    await rows.first().waitFor();
    assert.equal(await rows.count(), 100);
    const table = form.locator('.series-table');
    assert.ok(
      await table.evaluate((el) => {
        el.scrollTop = el.scrollHeight;
        return el.scrollTop > 0;
      }),
    );
    await form.getByRole('button', { name: '下一页' }).click();
    assert.equal(await form.count(), 1, 'paging a preview must not submit the chart');
    assert.equal(await table.evaluate((el) => el.scrollTop), 0);
    await page.setViewportSize({ width: 390, height: 844 });
    assert.equal(
      await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth),
      true,
    );
    assert.equal(await rows.first().locator('td').last().textContent(), '100');
    await form.getByLabel('标题').fill('改名');
    assert.equal(await rows.first().locator('td').last().textContent(), '100');
    await form.getByRole('button', { name: '下一页' }).click();
    assert.equal(await rows.count(), 1);
    assert.equal(await rows.first().locator('td').last().textContent(), '0');
    await form.getByRole('button', { name: '上一页' }).click();
    assert.equal(await rows.count(), 100);
    assert.deepEqual(await page.evaluate(() => window.seriesLoads), ['x']);
    await form.getByRole('button', { name: '取消' }).click();
    assert.equal(await page.getByRole('heading', { name: '改名' }).count(), 0);
    assert.deepEqual(errors, []);
    console.log(
      'PASS: workspace preserves edits during saves and keeps preview pagination in the form',
    );
  } finally {
    if (browser) await browser.close();
    await new Promise((resolve) => server.close(resolve));
  }
}
main().catch((error) => {
  console.error(error);
  process.exitCode = 1;
});
