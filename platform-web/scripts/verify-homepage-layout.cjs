const fs = require('node:fs');
const path = require('node:path');

const root = path.resolve(__dirname, '..');
const dashboardPath = path.join(root, 'src', 'views', 'dashboard', 'index.vue');
const source = fs.readFileSync(dashboardPath, 'utf8');

const workspace = fs.readFileSync(
  path.join(root, 'src/views/dashboard/workspace/PersonalWorkspace.vue'),
  'utf8',
);
const checks = [
  {
    name: 'workspace is the first content, without sample summaries',
    pass: /class="home-dashboard__frame">\s*<PersonalWorkspace/.test(source) &&
      !/marketOverviewItems|portfolio-ring|非实时样例/.test(source),
  },
  {
    name: 'personal workspace replaces old strategy list with bounded responsive cards',
    pass:
      source.includes('<PersonalWorkspace') &&
      workspace.includes('min-width: 0;') &&
      /@media\s*\(max-width:\s*800px\)[\s\S]*?\.cards\s*\{[\s\S]*?grid-template-columns:\s*1fr/.test(
        workspace,
      ) &&
      /\.card > header\s*\{[\s\S]*?padding-bottom:\s*10px/.test(workspace),
  },
];

const failed = checks.filter((check) => !check.pass);

for (const check of checks) {
  console.log(`${check.pass ? 'PASS' : 'FAIL'} ${check.name}`);
}

if (failed.length > 0) {
  process.exitCode = 1;
}
