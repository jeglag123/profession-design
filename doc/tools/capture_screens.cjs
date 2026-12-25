/**
 * 界面截图脚本（可选开发工具，不参与项目运行）。
 *
 * 依赖：Node.js 18+ 与 playwright-core。playwright-core 不随本项目安装，
 * 需要通过环境变量 PLAYWRIGHT_CORE 指向已有的 playwright-core 目录，
 * 浏览器使用本机已安装的 Microsoft Edge（channel = msedge）。
 *
 * 用法：
 *   node capture_screens.cjs [baseUrl] [outDir]
 *   默认 baseUrl = http://127.0.0.1:8010，outDir = ../assets/screens
 */
const fs = require('fs');
const path = require('path');

const corePath =
  process.env.PLAYWRIGHT_CORE ||
  'F:/vscode code/毕业设计/云端api选题/code/frontend/node_modules/playwright-core';
const { chromium } = require(corePath);

const baseUrl = process.argv[2] || 'http://127.0.0.1:8010';
const outDir = path.resolve(process.argv[3] || path.join(__dirname, '..', 'assets', 'screens'));
fs.mkdirSync(outDir, { recursive: true });

const TABS = [
  ['groups', '03-tab-groups'],
  ['suspected', '04-tab-suspected'],
  ['filtered', '05-tab-filtered'],
  ['merged', '06-tab-merged'],
  ['params', '07-tab-params'],
];

async function shoot(page, name, options = {}) {
  const file = path.join(outDir, `${name}.png`);
  await page.screenshot({ path: file, ...options });
  console.log('saved', file);
}

async function runAnalysis(page) {
  await page.click('#run-button');
  await page.waitForSelector('#result:not(.hidden)', { timeout: 120000 });
  await page.waitForTimeout(800);
}

(async () => {
  const browser = await chromium.launch({ channel: 'msedge', headless: true });
  const errors = [];

  // 桌面 1440x900：完整流程
  const desktop = await browser.newContext({ viewport: { width: 1440, height: 900 } });
  const page = await desktop.newPage();
  page.on('pageerror', (error) => errors.push(`pageerror: ${error.message}`));
  page.on('console', (message) => {
    if (message.type() === 'error') errors.push(`console: ${message.text()}`);
  });

  await page.goto(baseUrl, { waitUntil: 'networkidle' });
  await page.waitForFunction(
    () => {
      const meta = document.getElementById('dataset-meta');
      return meta && !meta.textContent.includes('加载中');
    },
    { timeout: 20000 }
  );
  await shoot(page, '01-landing-1440');

  await runAnalysis(page);
  await page.evaluate(() => window.scrollTo(0, 0));
  await shoot(page, '02-overview-1440');

  for (const [tab, name] of TABS) {
    await page.click(`#tabs .tab[data-tab="${tab}"]`);
    await page.waitForTimeout(400);
    await page.locator('#tabs').scrollIntoViewIfNeeded();
    await shoot(page, name);
  }

  await page.click('.seg[data-source="text"]');
  await page.waitForTimeout(300);
  await page.evaluate(() => window.scrollTo(0, 0));
  await shoot(page, '08-source-paste-1440');
  await desktop.close();

  // 桌面 1280x800
  const laptop = await browser.newContext({ viewport: { width: 1280, height: 800 } });
  const page2 = await laptop.newPage();
  page2.on('pageerror', (error) => errors.push(`pageerror: ${error.message}`));
  await page2.goto(baseUrl, { waitUntil: 'networkidle' });
  await page2.waitForFunction(
    () => {
      const meta = document.getElementById('dataset-meta');
      return meta && !meta.textContent.includes('加载中');
    },
    { timeout: 20000 }
  );
  await runAnalysis(page2);
  await shoot(page2, '09-overview-1280');
  await laptop.close();

  // 移动端 390x844
  const mobile = await browser.newContext({
    viewport: { width: 390, height: 844 },
    deviceScaleFactor: 2,
    isMobile: true,
    hasTouch: true,
  });
  const page3 = await mobile.newPage();
  page3.on('pageerror', (error) => errors.push(`pageerror: ${error.message}`));
  await page3.goto(baseUrl, { waitUntil: 'networkidle' });
  await page3.waitForFunction(
    () => {
      const meta = document.getElementById('dataset-meta');
      return meta && !meta.textContent.includes('加载中');
    },
    { timeout: 20000 }
  );
  await shoot(page3, '10-landing-390');
  await runAnalysis(page3);
  await shoot(page3, '11-overview-390');
  await mobile.close();

  await browser.close();
  if (errors.length) {
    console.error('前端错误：');
    for (const item of errors) console.error('  ' + item);
    process.exitCode = 1;
  } else {
    console.log('前端无报错');
  }
})();
