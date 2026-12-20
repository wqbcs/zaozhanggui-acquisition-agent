import test from 'node:test';
import assert from 'node:assert/strict';
import fs from 'node:fs/promises';
import ts from 'typescript';

const raw = await fs.readFile(new URL('./acquisition.ts', import.meta.url), 'utf8');
const source = raw.replace(
  /^import \{ ApiError, request \} from '\.\/api';\s*$/m,
  "class ApiError extends Error { constructor(status, code, message) { super(message); this.status = status; this.code = code; } }\nconst request = async () => { throw new Error('stub'); };\n",
);
if (source === raw) throw new Error('expected api import not found in acquisition.ts');
const { outputText } = ts.transpileModule(source, {
  compilerOptions: { target: ts.ScriptTarget.ES2020, module: ts.ModuleKind.ESNext },
});
const acq = await import(`data:text/javascript;base64,${Buffer.from(outputText).toString('base64')}`);

test('formatUnits 正确展示 18 位精度链上数量且不丢精度', () => {
  assert.equal(acq.formatUnits('0'), '0');
  assert.equal(acq.formatUnits('1000000000000000000'), '1');
  assert.equal(acq.formatUnits('1500000000000000000'), '1.5');
  assert.equal(acq.formatUnits('0001000000000000000000'), '1');
  assert.equal(acq.formatUnits('123456789012345678901234'), '123456.789012345678901234');
  assert.equal(acq.formatUnits('not-a-number'), '0');
  assert.equal(acq.formatUnits(null), '0');
  assert.equal(acq.formatUnits('1500', 2), '15');
});

test('parseTokenToUnits 与 formatUnits 往返一致并拒绝非法输入', () => {
  assert.equal(acq.parseTokenToUnits('1'), '1000000000000000000');
  assert.equal(acq.parseTokenToUnits('0.5'), '500000000000000000');
  assert.equal(acq.parseTokenToUnits(' 2.25 '), '2250000000000000000');
  assert.equal(acq.parseTokenToUnits('0.000000000000000001'), '1');
  assert.equal(acq.formatUnits(acq.parseTokenToUnits('12.345')), '12.345');
  assert.equal(acq.parseTokenToUnits(''), null);
  assert.equal(acq.parseTokenToUnits('1e18'), null);
  assert.equal(acq.parseTokenToUnits('-1'), null);
  assert.equal(acq.parseTokenToUnits('0.1234567890123456789'), null);
});

test('人民币元转分与分转元展示', () => {
  assert.equal(acq.parseYuanToFen('100'), 10000);
  assert.equal(acq.parseYuanToFen('99.5'), 9950);
  assert.equal(acq.parseYuanToFen('0.05'), 5);
  assert.equal(acq.parseYuanToFen('1.234'), null);
  assert.equal(acq.parseYuanToFen('abc'), null);
  assert.equal(acq.formatFen(10000), '¥100.00');
  assert.equal(acq.formatFen(null), '未填写');
});

test('shortAddress / shortHash 缩写', () => {
  assert.equal(acq.shortAddress('0xD3643aEE3cBaE320b273A30d18dbfe5D1517A6D5'), '0xD364…A6D5');
  assert.equal(acq.shortAddress(null), '—');
  const hash = `0x${'ab'.repeat(32)}`;
  assert.equal(acq.shortHash(hash), '0xabababab…ababab');
  assert.equal(acq.shortHash(undefined), '—');
});

test('publicTokenFromPath 仅匹配 /c/{16+} 活动路径', () => {
  assert.equal(acq.publicTokenFromPath('/c/AbCdEfGhIjKlMnOpQrStUvWx'), 'AbCdEfGhIjKlMnOpQrStUvWx');
  assert.equal(acq.publicTokenFromPath('/c/abc'), null);
  assert.equal(acq.publicTokenFromPath('/'), null);
  assert.equal(acq.publicTokenFromPath('/acquisition'), null);
  assert.equal(acq.publicTokenFromPath('/c/AbCdEfGhIjKlMnOpQrStUvWx/extra'), null);
});

test('buildCampaignBody 去空白、过滤空条件并保留内容结构', () => {
  const body = acq.buildCampaignBody({
    title: '  午市引流  ', goal: ' 拉新 ', audience: ' 周边白领 ', offerText: ' 第二份半价 ',
    offerConditions: [' 工作日 11:00-14:00 ', '  ', '每桌限用一次'], channels: ['QR', 'PROMOTER'],
    channelCopies: { QR: '扫码领取' }, executionSteps: ['张贴桌贴'], successMetrics: ['新增 50 人'],
    assumptions: ['客流稳定'], risks: ['薅羊毛'], marketingBudgetFen: 10000,
    rewardUnits: '1000000000000000000', maxConversions: 10,
    startsAt: '2026-12-18T02:00:00.000Z', expiresAt: '2026-12-31T15:59:00.000Z',
    // 编辑器对象的额外字段（如 rewardInput）必须被丢弃，不进入请求体
    rewardInput: '1',
  });
  assert.deepEqual(body, {
    title: '午市引流', goal: '拉新', audience: '周边白领',
    offer: { offer_text: '第二份半价', offer_conditions: ['工作日 11:00-14:00', '每桌限用一次'] },
    content: {
      channel_copies: { QR: '扫码领取' }, execution_steps: ['张贴桌贴'], success_metrics: ['新增 50 人'],
      assumptions: ['客流稳定'], risks: ['薅羊毛'],
    },
    channels: ['QR', 'PROMOTER'], marketing_budget_fen: 10000,
    reward_per_conversion_units: '1000000000000000000', max_conversions: 10,
    starts_at: '2026-12-18T02:00:00.000Z', expires_at: '2026-12-31T15:59:00.000Z',
  });
  assert.equal('rewardInput' in body, false);
});

test('本地时间输入与 ISO 互转（往返稳定）', () => {
  const iso = '2026-12-31T15:59:00.000Z';
  const local = acq.isoToLocalInput(iso);
  assert.match(local, /^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}$/);
  assert.equal(new Date(acq.localInputToIso(local)).getTime(), new Date(iso).getTime());
  assert.equal(acq.isoToLocalInput('bad'), '');
});

test('walletErrorCode 仅返回数值错误码，friendlyError 透传普通错误消息', () => {
  assert.equal(acq.walletErrorCode({ code: 4001 }), 4001);
  assert.equal(acq.walletErrorCode({ code: '4001' }), undefined);
  assert.equal(acq.walletErrorCode(null), undefined);
  assert.equal(acq.friendlyError(new Error('钱包未返回有效的交易哈希')), '钱包未返回有效的交易哈希');
  assert.equal(acq.friendlyError({ message: 'provider plain error' }), 'provider plain error');
  assert.equal(acq.friendlyError('oops'), '操作未完成，请重试。');
  assert.equal(acq.errorCodeOf(new Error('x')), undefined);
});

test('friendlyError 将 MetaMask 兼容性错误码映射为可操作的中文提示', () => {
  const unauthorized = Object.assign(new Error('The requested account and/or method has not been authorized by the user.'), { code: 4100 });
  assert.match(acq.friendlyError(unauthorized), /重新连接钱包/);
  assert.match(acq.friendlyError({ code: 4100 }), /未授权当前站点/);
  assert.match(acq.friendlyError({ code: 4001 }), /取消钱包操作/);
  assert.match(acq.friendlyError({ code: 4902 }), /尚未添加 ME 测试网/);
  assert.match(
    acq.friendlyError({ code: -32602, message: "Expected an array with at least one valid string HTTPS url 'rpcUrls'" }),
    /HTTPS RPC/,
  );
});