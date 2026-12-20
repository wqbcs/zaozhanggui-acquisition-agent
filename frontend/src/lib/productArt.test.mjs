import test from 'node:test';
import assert from 'node:assert/strict';
import fs from 'node:fs/promises';
import ts from 'typescript';
const source = await fs.readFile(new URL('./productArt.ts', import.meta.url), 'utf8');
const { outputText } = ts.transpileModule(source, { compilerOptions: { target: ts.ScriptTarget.ES2020, module: ts.ModuleKind.ESNext } });
const { productArtKey } = await import(`data:text/javascript;base64,${Buffer.from(outputText).toString('base64')}`);
test('套餐名称映射到对应菜品插画，未知套餐回退到通用套餐', () => {
  assert.equal(productArtKey('招牌牛腩饭单人餐'), 'brisket');
  assert.equal(productArtKey('双人分享套餐'), 'sharing');
  assert.equal(productArtKey('招牌饭'), 'signature');
  assert.equal(productArtKey('酸梅汤'), 'plum');
  assert.equal(productArtKey('柠檬水'), 'lemon');
  assert.equal(productArtKey('老板私房新菜'), 'tray');
  assert.equal(productArtKey(''), 'tray');
});