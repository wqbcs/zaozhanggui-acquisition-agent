import test from 'node:test';
import assert from 'node:assert/strict';
import fs from 'node:fs/promises';
import ts from 'typescript';

const source = await fs.readFile(new URL('./coverText.ts', import.meta.url), 'utf8');
const { outputText } = ts.transpileModule(source, { compilerOptions: { target: ts.ScriptTarget.ES2020, module: ts.ModuleKind.ESNext } });
const {
  fitCanvasText, canvasTextWidth, canvasTextInset,
  fitSingleLine, fitTextBlock, layoutCoverFrame, layoutCoverText, planCoverDecor,
} = await import(`data:text/javascript;base64,${Buffer.from(outputText).toString('base64')}`);

function context() {
  return {
    font: '',
    measureText(text) {
      const size = Number(this.font.match(/ (\d+)px /)?.[1] || 1);
      return { width: Array.from(text).length * size, actualBoundingBoxLeft: 3, actualBoundingBoxRight: Array.from(text).length * size + 2 };
    },
  };
}

const platforms = [
  ['xhs', 900, 1200], ['douyin', 900, 1600], ['kuaishou', 1080, 1920], ['shipinhao', 1080, 1260],
  ['bilibili', 1600, 900], ['dianping', 1200, 900], ['square', 1080, 1080], ['wechat', 1175, 500],
];
const widePlatforms = new Set(['bilibili', 'dianping', 'wechat']);
const templates = ['editorial', 'neon', 'collage', 'minimal', 'sticker', 'contrast', 'afternoon', 'spicy', 'fresh', 'midnight', 'market', 'handwritten'];
const bands = ['top', 'middle', 'bottom'];
const padOf = width => Math.round(Math.max(28, Math.min(72, width * .065)));
const eps = .01;
const inside = (value, min, max) => value >= min - eps && value <= max + eps;

function rotatedExtents(width, height, angle) {
  const c = Math.abs(Math.cos(angle)); const s = Math.abs(Math.sin(angle));
  return { x: (width / 2) * c + (height / 2) * s, y: (width / 2) * s + (height / 2) * c };
}

function decorBoxes(plan) {
  const boxes = [];
  if (plan.editorialBadge) { const b = plan.editorialBadge; boxes.push({ name: 'editorialBadge', left: b.cx - b.r, top: b.cy - b.r, right: b.cx + b.r, bottom: b.cy + b.r }); }
  if (plan.collageNote) { const n = plan.collageNote; const e = rotatedExtents(n.width, n.height, n.angle); boxes.push({ name: 'collageNote', left: n.cx - e.x, top: n.cy - e.y, right: n.cx + e.x, bottom: n.cy + e.y }); }
  if (plan.collageTape) { const t = plan.collageTape; const e = rotatedExtents(t.width, t.height, t.angle); boxes.push({ name: 'collageTape', left: t.cx - e.x, top: t.cy - e.y, right: t.cx + e.x, bottom: t.cy + e.y }); }
  if (plan.stickerBurst) { const b = plan.stickerBurst; boxes.push({ name: 'stickerBurst', left: b.cx - b.outer, top: b.cy - b.outer, right: b.cx + b.outer, bottom: b.cy + b.outer }); }
  if (plan.spicyDiamond) { const d = plan.spicyDiamond; boxes.push({ name: 'spicyDiamond', left: d.cx - d.half, top: d.cy - d.half, right: d.cx + d.half, bottom: d.cy + d.half }); }
  if (plan.midnightHalo) { const h = plan.midnightHalo; boxes.push({ name: 'midnightHalo', left: h.cx - h.r, top: h.cy - h.r, right: h.cx + h.r, bottom: h.cy + h.r }); }
  if (plan.marketStamp) { const s = plan.marketStamp; boxes.push({ name: 'marketStamp', left: s.cx - s.half, top: s.cy - s.half, right: s.cx + s.half, bottom: s.cy + s.half }); }
  if (plan.freshStroke) { const s = plan.freshStroke; const band = s.amplitude + s.lineWidth / 2; boxes.push({ name: 'freshStroke', left: s.x - s.lineWidth / 2, top: s.y - band, right: s.x + s.width + s.lineWidth / 2, bottom: s.y + band, line: true }); }
  if (plan.handwrittenStroke) { const s = plan.handwrittenStroke; const band = s.amplitude + s.lineWidth / 2; boxes.push({ name: 'handwrittenStroke', left: s.x - s.lineWidth / 2, top: s.y - band, right: s.x + s.width + s.lineWidth / 2, bottom: s.y + band, line: true }); }
  if (plan.freshLeaf) {
    const l = plan.freshLeaf; const ex = Math.sqrt((l.rx * Math.cos(l.angle)) ** 2 + (l.ry * Math.sin(l.angle)) ** 2); const ey = Math.sqrt((l.rx * Math.sin(l.angle)) ** 2 + (l.ry * Math.cos(l.angle)) ** 2);
    boxes.push({ name: 'freshLeaf', left: l.cx - ex, top: l.cy - ey, right: l.cx + ex, bottom: l.cy + ey });
  }
  if (plan.handwrittenTape) { const t = plan.handwrittenTape; const e = rotatedExtents(t.width, t.height, t.angle); boxes.push({ name: 'handwrittenTape', left: t.cx - e.x, top: t.cy - e.y, right: t.cx + e.x, bottom: t.cy + e.y }); }
  return boxes;
}

test('封面长标题缩小后完整保留，每行字形位于可用宽度内', () => {
  const canvas = context();
  const title = '今日招牌现炒小馆'.repeat(5);
  const result = fitCanvasText(canvas, title, 784, 3, 76, 800, 'sans-serif');
  assert.equal(result.lines.join(''), title);
  assert.ok(result.lines.length <= 3);
  assert.ok(result.fontSize < 76);
  assert.ok(result.lines.every(line => canvasTextWidth(canvas, line) <= 784));
  assert.equal(canvasTextInset(canvas, result.lines[0]), 3);
});

test('横版长副标题完整保留，换行内容合并后仍能排入两行', () => {
  const canvas = context();
  const content = '现点现做热气上桌一口就记住'.repeat(10);
  const result = fitCanvasText(canvas, `${content}\n 招牌推荐`, 768, 2, 43, 500, 'serif');
  assert.equal(result.lines.join(''), `${content} 招牌推荐`);
  assert.ok(result.lines.length <= 2);
  assert.ok(result.lines.every(line => canvasTextWidth(canvas, line) <= 768));
});

test('安全区框架：所有平台下页脚、角标行、文字区互不重叠且都落在画布内边距之内', () => {
  for (const [, width, height] of platforms) {
    const pad = padOf(width); const scale = width / 900;
    for (const band of bands) {
      const frame = layoutCoverFrame({ width, height, pad, scale, band });
      const { content, textBox, tagRow, footerY, footerHeight, gap } = frame;
      assert.ok(inside(content.left, 0, width) && inside(content.right, 0, width));
      assert.ok(footerY + footerHeight <= content.bottom + eps, `${width}x${height} ${band} 页脚越过安全区底边`);
      assert.ok(inside(tagRow.top, content.top, content.bottom) && tagRow.top + tagRow.height <= content.bottom + eps);
      if (band === 'bottom') {
        assert.ok(tagRow.top + tagRow.height <= textBox.top + eps, `${width}x${height} 顶部角标压到文字区`);
        assert.ok(textBox.bottom <= footerY - gap + eps, `${width}x${height} 文字区压到页脚`);
      } else {
        assert.ok(textBox.bottom <= tagRow.top - gap + eps, `${width}x${height} 文字区压到角标行`);
        assert.ok(textBox.top >= content.top - eps);
      }
      assert.ok(textBox.bottom > textBox.top, `${width}x${height} ${band} 文字区高度不足`);
    }
  }
});

test('回归：标题不再顶到画布上沿，默认标题带从安全区顶部起排', () => {
  const canvas = context();
  const width = 900; const height = 1200; const pad = padOf(width); const scale = 1;
  const frame = layoutCoverFrame({ width, height, pad, scale, band: 'top' });
  const layout = layoutCoverText(canvas, {
    title: '上午十点发', description: '现点现做 · 热气上桌 · 一口就记住',
    maxWidth: frame.content.right - frame.content.left, boxTop: frame.textBox.top, boxBottom: frame.textBox.bottom,
    band: 'top', titleSize: 86, titleMaxLines: 3, titleWeight: 800, descSize: 24, descMaxLines: 2, descWeight: 500, family: 'sans-serif',
  });
  assert.equal(layout.title.top, frame.textBox.top);
  assert.ok(layout.title.top >= pad, '标题必须留在安全区内，不能贴到 y=0');
  assert.ok(layout.description.top > layout.title.top + layout.title.height - eps);
  assert.ok(layout.bottom <= frame.textBox.bottom + eps);
  assert.ok(layout.bottom < frame.tagRow.top, '标题与副标题必须停在角标行上方');
});

test('三种标题带与八个平台：任意长度的标题、副标题都完整落在文字区内', () => {
  const canvas = context();
  const title = '今日招牌现炒小馆'.repeat(5).slice(0, 40);
  const description = '现点现做热气上桌一口就记住'.repeat(15).slice(0, 150);
  for (const [id, width, height] of platforms) {
    const pad = padOf(width); const scale = width / 900; const wide = widePlatforms.has(id);
    const baseSize = Math.round(Math.min(width * (wide ? .075 : .105), height * (wide ? .13 : .072)));
    for (const band of bands) {
      const frame = layoutCoverFrame({ width, height, pad, scale, band });
      const maxWidth = frame.content.right - frame.content.left;
      const layout = layoutCoverText(canvas, {
        title, description, maxWidth, boxTop: frame.textBox.top, boxBottom: frame.textBox.bottom, band,
        titleSize: baseSize, titleMaxLines: wide ? 2 : 3, titleWeight: 800,
        descSize: 24 * scale, descMaxLines: 2, descWeight: 500, family: 'sans-serif',
      });
      assert.ok(layout.top >= frame.textBox.top - eps, `${id} ${band} 标题上越界`);
      assert.ok(layout.bottom <= frame.textBox.bottom + eps, `${id} ${band} 副标题下越界`);
      assert.ok(layout.title.lines.length >= 1 && layout.title.lines.length <= (wide ? 2 : 3));
      assert.ok(layout.description.lines.length <= 2);
      assert.ok(layout.title.lines.every(line => canvasTextWidth(canvas, line) <= maxWidth + eps));
      assert.ok(layout.description.lines.every(line => canvasTextWidth(canvas, line) <= maxWidth + eps));
      assert.ok(layout.description.top >= layout.title.top + layout.title.height - eps);
    }
  }
});

test('单行文本：价格贴纸超长时自动缩字，仍放不下才用省略号截断', () => {
  const canvas = context();
  const short = fitSingleLine(canvas, '双人餐 59.9 元', { maxWidth: 400, fontSize: 24, weight: 800, family: 'sans-serif' });
  assert.equal(short.text, '双人餐 59.9 元');
  assert.equal(short.fontSize, 24);
  assert.ok(short.width <= 400);
  const long = fitSingleLine(canvas, '超长价格文案'.repeat(6), { maxWidth: 260, fontSize: 24, weight: 800, family: 'sans-serif' });
  assert.ok(long.width <= 260 + eps);
  assert.ok(long.text.endsWith('…'));
  const tiny = fitSingleLine(canvas, '特惠双人套餐到店核销立减二十元', { maxWidth: 60, fontSize: 24, weight: 800, family: 'sans-serif' });
  assert.ok(tiny.width <= 60 + eps);
  assert.ok(tiny.fontSize >= 10);
});

test('文本块：超高时自动缩字号直到高度不越界', () => {
  const canvas = context();
  const block = fitTextBlock(canvas, '今日招牌'.repeat(8), { maxWidth: 300, maxHeight: 120, maxLines: 3, fontSize: 80, weight: 800, family: 'sans-serif', lineHeight: 1.04, minFontSize: 8 });
  assert.ok(block.height <= 120 + eps);
  assert.ok(block.lines.length <= 3);
  assert.ok(block.lines.every(line => canvasTextWidth(canvas, line) <= 300 + eps));
  assert.ok(block.fontSize < 80);
});

test('装饰元素：八个平台十二套模板都留在安全区内，且不与标题列重叠', () => {
  for (const [id, width, height] of platforms) {
    const pad = padOf(width); const scale = width / 900;
    for (const band of bands) {
      const frame = layoutCoverFrame({ width, height, pad, scale, band });
      const { content } = frame;
      for (const template of templates) {
        const plan = planCoverDecor({ template, frame, band, scale, width, pad });
        const label = `${id} ${template} ${band}`;
        assert.ok(plan.clearanceRight >= 0);
        assert.ok(plan.clearanceRight <= (content.right - content.left) * .5 + eps, `${label} 让位过宽`);
        const usableRight = content.right - plan.clearanceRight;
        assert.ok(usableRight - content.left >= (content.right - content.left) * .5 - eps, `${label} 标题可用宽度不足一半`);
        if (plan.afternoonBlob) {
          const b = plan.afternoonBlob;
          assert.ok(inside(b.cx - b.r, 0, width) && inside(b.cx + b.r, 0, width), `${label} 下午茶色块横向越界`);
          assert.ok(inside(b.cy - b.r, 0, height) && inside(b.cy + b.r, 0, height), `${label} 下午茶色块纵向越界`);
        }
        if (plan.marketScallop) assert.ok(plan.marketScallop.radius <= pad * .72 + eps, `${label} 市集花边压进标题区`);
        for (const box of decorBoxes(plan)) {
          assert.ok(box.left >= content.left - eps, `${label} ${box.name} 越过安全区左边 ${box.left.toFixed(1)} < ${content.left}`);
          assert.ok(box.top >= content.top - eps, `${label} ${box.name} 越过安全区上边 ${box.top.toFixed(1)} < ${content.top}`);
          assert.ok(box.right <= content.right + eps, `${label} ${box.name} 越过安全区右边 ${box.right.toFixed(1)} > ${content.right}`);
          assert.ok(box.bottom <= content.bottom + eps, `${label} ${box.name} 越过安全区下边 ${box.bottom.toFixed(1)} > ${content.bottom}`);
          if (!box.line) assert.ok(box.left >= usableRight - eps, `${label} ${box.name} 侵入标题可用列 ${box.left.toFixed(1)} < ${usableRight.toFixed(1)}`);
          if (box.line) {
            if (frame.tagAtTop) assert.ok(box.bottom <= frame.textBox.top + eps, `${label} ${box.name} 压到顶部角标行下方文字`);
            else assert.ok(box.top >= frame.textBox.bottom - eps, `${label} ${box.name} 压到底部文字区`);
          }
        }
      }
    }
  }
});