import test from 'node:test';
import assert from 'node:assert/strict';
import fs from 'node:fs';
import path from 'node:path';
import { execFileSync } from 'node:child_process';
import { fileURLToPath } from 'node:url';

const __dirname = path.dirname(fileURLToPath(import.meta.url));
const MP_ROOT = path.resolve(__dirname, '..');

function walkFiles(dir, ignoreDirs = new Set()) {
  const results = [];
  for (const entry of fs.readdirSync(dir, { withFileTypes: true })) {
    if (ignoreDirs.has(entry.name)) continue;
    const full = path.join(dir, entry.name);
    if (entry.isDirectory()) {
      results.push(...walkFiles(full, ignoreDirs));
    } else {
      results.push(full);
    }
  }
  return results;
}

test('app.json and all page/component JSONs strictly forbid Skyline and glass-easel', () => {
  const jsonFiles = walkFiles(MP_ROOT, new Set(['tests', 'node_modules'])).filter((f) => f.endsWith('.json'));
  assert.ok(jsonFiles.length >= 15, `Expected >= 15 json files, found ${jsonFiles.length}`);

  for (const file of jsonFiles) {
    const raw = fs.readFileSync(file, 'utf-8');
    const parsed = JSON.parse(raw);
    const lower = raw.toLowerCase();
    assert.ok(!lower.includes('"skyline"'), `${file} must not enable Skyline`);
    assert.ok(!lower.includes('glass-easel'), `${file} must not enable glass-easel`);
    assert.equal(parsed.renderer, undefined, `${file} must not set renderer`);
    assert.equal(parsed.rendererOptions, undefined, `${file} must not set rendererOptions`);
    assert.equal(parsed.componentFramework, undefined, `${file} must not set componentFramework`);
  }
});

test('project.config.json uses valid appid and miniprogramRoot', () => {
  const cfgPath = path.join(MP_ROOT, 'project.config.json');
  const cfg = JSON.parse(fs.readFileSync(cfgPath, 'utf-8'));
  assert.match(cfg.appid, /^(touristappid|wx[0-9a-f]{16})$/);
  assert.equal(cfg.compileType, 'miniprogram');
  assert.equal(cfg.miniprogramRoot, './');
  assert.equal(cfg.setting.es6, true);
  assert.equal(cfg.setting.enhance, true);
});

test('all registered pages and custom components have complete 4-file sets', () => {
  const appJson = JSON.parse(fs.readFileSync(path.join(MP_ROOT, 'app.json'), 'utf-8'));
  assert.ok(Array.isArray(appJson.pages) && appJson.pages.length === 6);
  assert.equal(appJson.tabBar.custom, true);
  assert.equal(appJson.tabBar.list.length, 4);

  const componentTargets = new Set(['custom-tab-bar/index']);
  for (const pagePath of appJson.pages) {
    for (const ext of ['.wxml', '.wxss', '.js', '.json']) {
      const target = path.join(MP_ROOT, `${pagePath}${ext}`);
      assert.ok(fs.existsSync(target), `Missing page file: ${target}`);
    }
    const pageJson = JSON.parse(fs.readFileSync(path.join(MP_ROOT, `${pagePath}.json`), 'utf-8'));
    if (pageJson.usingComponents) {
      for (const compPath of Object.values(pageJson.usingComponents)) {
        componentTargets.add(compPath.replace(/^\/+/, ''));
      }
    }
  }

  for (const comp of componentTargets) {
    for (const ext of ['.wxml', '.wxss', '.js', '.json']) {
      const target = path.join(MP_ROOT, `${comp}${ext}`);
      assert.ok(fs.existsSync(target), `Missing component file: ${target}`);
    }
  }
});

test('WXSS includes @supports not backdrop-filter WebView high-contrast fallback', () => {
  const tokensWxss = fs.readFileSync(path.join(MP_ROOT, 'styles/tokens.wxss'), 'utf-8');
  const tabBarWxss = fs.readFileSync(path.join(MP_ROOT, 'custom-tab-bar/index.wxss'), 'utf-8');
  assert.match(tokensWxss, /@supports not \(\(backdrop-filter: blur\(1px\)\)/);
  assert.match(tabBarWxss, /@supports not \(\(backdrop-filter: blur\(1px\)\)/);
});

test('WeChat review compliance: no free-chat AI box, no forced cold-start login, no bilibili links', () => {
  const ragWxml = fs.readFileSync(path.join(MP_ROOT, 'components/rag-sheet/index.wxml'), 'utf-8');
  assert.ok(!/<input[\s>]/i.test(ragWxml), 'rag-sheet must NOT contain a free-chat <input>');
  assert.ok(!/<textarea[\s>]/i.test(ragWxml), 'rag-sheet must NOT contain a free-chat <textarea>');

  const appJs = fs.readFileSync(path.join(MP_ROOT, 'app.js'), 'utf-8');
  assert.ok(!appJs.includes('wx.login'), 'app.js must NOT call wx.login on cold start');

  const allFiles = walkFiles(MP_ROOT, new Set(['tests', 'node_modules']));
  for (const file of allFiles) {
    const content = fs.readFileSync(file, 'utf-8');
    assert.ok(!/bilibili\.com/i.test(content), `Disallowed external link in ${file}`);
  }
});

test('main package total size is well under 2 MB WeChat limit and all JS parses cleanly', () => {
  const pkgFiles = walkFiles(MP_ROOT, new Set(['tests', 'node_modules'])).filter(
    (f) => path.basename(f) !== 'README.md'
  );
  let totalBytes = 0;
  for (const file of pkgFiles) {
    totalBytes += fs.statSync(file).size;
    if (file.endsWith('.js')) {
      execFileSync(process.execPath, ['--check', file]);
    }
  }
  assert.ok(totalBytes < 512 * 1024, `Expected lightweight main package < 512KB, got ${totalBytes}B`);
  assert.ok(totalBytes < 2 * 1024 * 1024, `Main package exceeded 2MB: ${totalBytes}B`);
});

test('WebView WXSS/WXML alignment guardrails: styleIsolation, :host, box-sizing, button v2 reset, no multiline <text>', () => {
  const appWxss = fs.readFileSync(path.join(MP_ROOT, 'app.wxss'), 'utf-8');
  assert.match(appWxss, /button:not\(\[size='mini'\]\)/, 'app.wxss must override WeChat style:v2 button:not([size="mini"]) width/margin');
  assert.match(appWxss, /box-sizing:\s*border-box;/, 'app.wxss must set box-sizing: border-box');

  const compDirs = [
    'custom-tab-bar',
    ...fs.readdirSync(path.join(MP_ROOT, 'components')).map((name) => path.join('components', name))
  ];
  for (const relDir of compDirs) {
    const jsPath = path.join(MP_ROOT, relDir, 'index.js');
    const wxssPath = path.join(MP_ROOT, relDir, 'index.wxss');
    if (!fs.existsSync(jsPath)) continue;
    const js = fs.readFileSync(jsPath, 'utf-8');
    const wxss = fs.readFileSync(wxssPath, 'utf-8');
    assert.match(js, /styleIsolation\s*:\s*['"]apply-shared['"]/, `${relDir}/index.js must set styleIsolation: 'apply-shared'`);
    assert.match(wxss, /:host\s*\{/, `${relDir}/index.wxss must style :host to prevent flex/grid collapse`);
    assert.match(wxss, /box-sizing:\s*border-box;/, `${relDir}/index.wxss must declare box-sizing: border-box`);
  }

  const navBarWxml = fs.readFileSync(path.join(MP_ROOT, 'components/nav-bar/index.wxml'), 'utf-8');
  assert.match(navBarWxml, /padding-top:\s*\{\{capsuleTop\}\}px/, 'nav-bar must align top directly to capsuleTop');
  assert.match(navBarWxml, /height:\s*\{\{capsuleHeight\}\}px/, 'nav-bar inner row must match capsuleHeight');

  const allFiles = walkFiles(MP_ROOT, new Set(['tests', 'node_modules']));
  for (const file of allFiles) {
    if (file.endsWith('.wxss')) {
      const wxss = fs.readFileSync(file, 'utf-8');
      assert.ok(!/(^|[}\s,])\*\s*\{/.test(wxss), `${file} must not use unsupported WXSS wildcard * selector`);
      assert.ok(!/\binset\s*:/.test(wxss), `${file} must avoid CSS inset shorthand for older WebView compatibility`);
    }
    if (file.endsWith('.wxml')) {
      const wxml = fs.readFileSync(file, 'utf-8');
      const re = /<text\b[^>]*>([\s\S]*?)<\/text>/g;
      let m;
      while ((m = re.exec(wxml))) {
        assert.ok(
          !m[1].includes('\n'),
          `${file} contains multi-line <text> which renders extra blank lines in WeChat WebView: ${m[0].slice(0, 80)}`
        );
      }

      // Check paired .wxss for classes with white-space: pre / pre-wrap — their WXML tags must not wrap with leading/trailing newlines
      const pairedWxss = file.replace(/\.wxml$/, '.wxss');
      if (fs.existsSync(pairedWxss)) {
        const wxss = fs.readFileSync(pairedWxss, 'utf-8');
        const preClasses = [];
        const ruleRe = /\.([a-zA-Z0-9_-]+)[^{]*\{[^}]*white-space\s*:\s*pre(?:-[a-z]+)?\s*;/g;
        let rm;
        while ((rm = ruleRe.exec(wxss))) {
          preClasses.push(rm[1]);
        }
        for (const cls of preClasses) {
          const tagRe = new RegExp(`<([a-zA-Z0-9-]+)\\b[^>]*class="[^"]*\\b${cls}\\b[^"]*"[^>]*>([\\s\\S]*?)<\\/\\1>`, 'g');
          let tm;
          while ((tm = tagRe.exec(wxml))) {
            assert.ok(
              !/^\s*\n|\n\s*$/.test(tm[2]),
              `${file} has leading/trailing newline inside white-space:pre* element .${cls}: ${tm[0].slice(0, 80)}`
            );
          }
        }
      }
    }
  }
});
