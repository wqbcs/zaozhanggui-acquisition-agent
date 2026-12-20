type TextContext = Pick<CanvasRenderingContext2D, 'font' | 'measureText'>;

export type CoverBand = 'top' | 'middle' | 'bottom';
export type CoverDecorTemplate = 'editorial' | 'neon' | 'collage' | 'minimal' | 'sticker' | 'contrast'
  | 'afternoon' | 'spicy' | 'fresh' | 'midnight' | 'market' | 'handwritten';

export interface CoverRect { left: number; top: number; right: number; bottom: number }

export interface CoverTextBlock {
  lines: string[];
  fontSize: number;
  /** 行与行之间的垂直步进（像素） */
  lineHeight: number;
  /** 整个文本块的像素高度（首行顶到末行字底） */
  height: number;
}

export interface CoverFrameLayout {
  content: CoverRect;
  textBox: { top: number; bottom: number };
  /** 角标与价格贴纸所在的整行（两者垂直居中对齐） */
  tagRow: { top: number; height: number };
  tagHeight: number;
  footerY: number;
  footerFontSize: number;
  footerHeight: number;
  gap: number;
  tagAtTop: boolean;
}

export interface CoverDecorPlan {
  /** 标题区域右侧需要让出的宽度，避免被角标/印章压住 */
  clearanceRight: number;
  editorialBadge: { cx: number; cy: number; r: number } | null;
  collageNote: { cx: number; cy: number; width: number; height: number; angle: number } | null;
  collageTape: { cx: number; cy: number; width: number; height: number; angle: number } | null;
  stickerBurst: { cx: number; cy: number; outer: number; inner: number } | null;
  spicyDiamond: { cx: number; cy: number; half: number } | null;
  midnightHalo: { cx: number; cy: number; r: number } | null;
  marketScallop: { radius: number; count: number } | null;
  marketStamp: { cx: number; cy: number; half: number; angle: number } | null;
  freshStroke: { x: number; y: number; width: number; lineWidth: number; amplitude: number } | null;
  freshLeaf: { cx: number; cy: number; rx: number; ry: number; angle: number } | null;
  handwrittenStroke: { x: number; y: number; width: number; lineWidth: number; amplitude: number } | null;
  handwrittenTape: { cx: number; cy: number; width: number; height: number; angle: number } | null;
  afternoonBlob: { cx: number; cy: number; r: number } | null;
}

export function canvasTextWidth(context: TextContext, text: string) {
  const metrics = context.measureText(text);
  return Math.max(metrics.width, metrics.actualBoundingBoxRight || 0) + Math.max(0, metrics.actualBoundingBoxLeft || 0);
}

export function fitCanvasText(context: TextContext, text: string, maxWidth: number, maxLines: number, fontSize: number, weight: number, family: string) {
  const content = text.replace(/\s+/g, ' ').trim();
  let size = Math.max(1, Math.round(fontSize));
  let lines: string[] = [];
  do {
    context.font = `${weight} ${size}px ${family}`;
    lines = [];
    let line = '';
    for (const character of Array.from(content)) {
      if (line && canvasTextWidth(context, line + character) > maxWidth) {
        lines.push(line);
        line = character;
      } else line += character;
    }
    if (line) lines.push(line);
    if (lines.length <= maxLines && lines.every(value => canvasTextWidth(context, value) <= maxWidth)) break;
    size -= 1;
  } while (size > 0);
  return { lines, fontSize: Math.max(1, size) };
}

export function canvasTextInset(context: TextContext, text: string) {
  return Math.max(0, context.measureText(text).actualBoundingBoxLeft || 0);
}

function wrapLines(context: TextContext, content: string, maxWidth: number) {
  const lines: string[] = [];
  let line = '';
  for (const character of Array.from(content)) {
    if (line && canvasTextWidth(context, line + character) > maxWidth) {
      lines.push(line);
      line = character;
    } else line += character;
  }
  if (line) lines.push(line);
  return lines;
}

/**
 * 在给定宽、高、行数内排入一段文本：先按宽度贪心换行，放不下就逐级缩小字号，
 * 直到行数、每行宽度和文本块总高度同时满足，保证不会越出文本区域。
 */
export function fitTextBlock(context: TextContext, text: string, options: {
  maxWidth: number; maxHeight: number; maxLines: number; fontSize: number; weight: number; family: string;
  lineHeight?: number; minFontSize?: number;
}): CoverTextBlock {
  const content = text.replace(/\s+/g, ' ').trim();
  const lineRatio = options.lineHeight ?? 1.04;
  const requested = Math.max(1, Math.round(options.fontSize));
  const minSize = Math.max(1, Math.min(requested, Math.round(options.minFontSize ?? 1)));
  const blockHeight = (count: number, size: number, lineHeight: number) => count ? (count - 1) * lineHeight + Math.round(size * 1.05) : 0;
  let size = requested;
  let lines: string[] = [];
  let lineHeight = Math.max(1, Math.round(size * lineRatio));
  let height = 0;
  for (;;) {
    context.font = `${options.weight} ${size}px ${options.family}`;
    lines = wrapLines(context, content, options.maxWidth);
    lineHeight = Math.max(1, Math.round(size * lineRatio));
    height = blockHeight(lines.length, size, lineHeight);
    const fits = lines.length <= options.maxLines
      && lines.every(value => canvasTextWidth(context, value) <= options.maxWidth)
      && height <= options.maxHeight;
    if (fits || size <= minSize) break;
    size -= 1;
  }
  return { lines, fontSize: size, lineHeight, height: blockHeight(lines.length, size, lineHeight) };
}

/** 单行文本适配：先缩字号，仍放不下再以省略号截断，返回内容永远不超过 maxWidth。 */
export function fitSingleLine(context: TextContext, text: string, options: {
  maxWidth: number; fontSize: number; weight: number; family: string; minFontSize?: number;
}): { text: string; fontSize: number; width: number } {
  const content = text.replace(/\s+/g, ' ').trim();
  const requested = Math.max(1, Math.round(options.fontSize));
  const defaultMin = Math.max(10, Math.round(requested * .6));
  const minSize = Math.max(1, Math.min(requested, Math.round(options.minFontSize ?? defaultMin)));
  let size = requested;
  context.font = `${options.weight} ${size}px ${options.family}`;
  if (!content || canvasTextWidth(context, content) <= options.maxWidth) {
    return { text: content, fontSize: size, width: content ? canvasTextWidth(context, content) : 0 };
  }
  while (size > minSize) {
    size -= 1;
    context.font = `${options.weight} ${size}px ${options.family}`;
    if (canvasTextWidth(context, content) <= options.maxWidth) {
      return { text: content, fontSize: size, width: canvasTextWidth(context, content) };
    }
  }
  let characters = Array.from(content);
  let value = `${content}…`;
  while (canvasTextWidth(context, value) > options.maxWidth && characters.length > 1) {
    characters = characters.slice(0, -1);
    value = `${characters.join('')}…`;
  }
  const width = canvasTextWidth(context, value);
  return width <= options.maxWidth ? { text: value, fontSize: size, width } : { text: '', fontSize: size, width: 0 };
}

/**
 * 封面安全区与固定栏位：内容统一收在 [pad, width-pad] × [pad, height-pad] 内。
 * 页脚水印贴安全区底边；来源角标与价格贴纸占一行，在页脚上方留出间距；
 * 标题带在底部（band === 'bottom'）时这一行移到顶部，文字区域夹在两者之间。
 */
export function layoutCoverFrame(spec: { width: number; height: number; pad: number; scale: number; band: CoverBand }): CoverFrameLayout {
  const { width, height, pad, scale, band } = spec;
  const content: CoverRect = { left: pad, top: pad, right: width - pad, bottom: height - pad };
  const footerFontSize = Math.max(11, Math.round(16 * scale));
  const footerHeight = Math.max(footerFontSize, Math.round(footerFontSize * 1.15));
  const footerY = content.bottom - footerHeight;
  const gap = Math.max(8, Math.round(12 * scale));
  const rowHeight = Math.round(50 * scale);
  const tagHeight = Math.round(44 * scale);
  const textInset = Math.round(18 * scale);
  const tagAtTop = band === 'bottom';
  const rowTop = tagAtTop ? content.top : footerY - gap - rowHeight;
  const textTop = tagAtTop ? rowTop + rowHeight + textInset : content.top;
  const textBottom = tagAtTop ? footerY - gap : rowTop - textInset;
  return {
    content,
    textBox: { top: textTop, bottom: Math.max(textTop + 40, textBottom) },
    tagRow: { top: rowTop, height: rowHeight },
    tagHeight,
    footerY,
    footerFontSize,
    footerHeight,
    gap,
    tagAtTop,
  };
}

export interface CoverTextLayout {
  title: CoverTextBlock & { top: number };
  description: CoverTextBlock & { top: number };
  top: number;
  bottom: number;
  gap: number;
}

/**
 * 标题 + 副标题整体排版：先按区域高度算出真正放得下的字号，再按 top / middle / bottom 锚定，
 * 结果永远落在 [boxTop, boxBottom] 内，不会顶出画布或压到角标行 / 页脚。
 */
export function layoutCoverText(context: TextContext, spec: {
  title: string; description: string; maxWidth: number;
  boxTop: number; boxBottom: number; band: CoverBand;
  titleSize: number; titleMaxLines: number; titleWeight: number;
  descSize: number; descMaxLines: number; descWeight: number; family: string;
}): CoverTextLayout {
  const avail = Math.max(1, spec.boxBottom - spec.boxTop);
  let titleSize = Math.max(1, Math.round(spec.titleSize));
  let descSize = Math.max(1, Math.round(spec.descSize));
  const titleMin = Math.min(titleSize, 12);
  const descMin = Math.min(descSize, 8);
  let title: CoverTextBlock = { lines: [], fontSize: titleSize, lineHeight: titleSize, height: 0 };
  let description: CoverTextBlock = { lines: [], fontSize: descSize, lineHeight: descSize, height: 0 };
  let gap = 0;
  for (let attempt = 0; attempt < 120; attempt += 1) {
    title = fitTextBlock(context, spec.title, {
      maxWidth: spec.maxWidth, maxHeight: avail, maxLines: spec.titleMaxLines,
      fontSize: titleSize, weight: spec.titleWeight, family: spec.family, lineHeight: 1.04, minFontSize: titleMin,
    });
    gap = Math.max(8, Math.round(descSize * .75));
    const descRoom = avail - title.height - gap;
    description = fitTextBlock(context, spec.description, {
      maxWidth: spec.maxWidth, maxHeight: Math.max(1, descRoom), maxLines: spec.descMaxLines,
      fontSize: descSize, weight: spec.descWeight, family: spec.family, lineHeight: 1.42, minFontSize: descMin,
    });
    const total = title.height + gap + description.height;
    if (total <= avail) break;
    if (titleSize > titleMin) titleSize = Math.max(titleMin, Math.round(titleSize * .92));
    else if (descSize > descMin) descSize = Math.max(descMin, Math.round(descSize * .92));
    else break;
  }
  const total = title.height + gap + description.height;
  const free = Math.max(0, avail - total);
  const desired = spec.band === 'top' ? 0 : spec.band === 'middle' ? free / 2 : free;
  const top = Math.round(spec.boxTop + Math.max(0, Math.min(free, desired)));
  return {
    title: { ...title, top },
    description: { ...description, top: top + title.height + gap },
    top,
    bottom: top + total,
    gap,
  };
}

function rotatedHalfExtents(width: number, height: number, angle: number) {
  const c = Math.abs(Math.cos(angle));
  const s = Math.abs(Math.sin(angle));
  return { x: (width / 2) * c + (height / 2) * s, y: (width / 2) * s + (height / 2) * c };
}

/**
 * 所有装饰元素的落位计划：统一锚定在安全区（content）或文本区域（textBox）之内，
 * 并给出右侧让位宽度 clearanceRight，保证标题/副标题不会与角标、印章、贴纸互相重叠。
 */
export function planCoverDecor(spec: { template: CoverDecorTemplate; frame: CoverFrameLayout; band: CoverBand; scale: number; width: number; pad: number }): CoverDecorPlan {
  const { template, frame, scale: s, width, pad } = spec;
  const c = frame.content;
  const tb = frame.textBox;
  const gap = frame.gap;
  const contentWidth = c.right - c.left;
  const plan: CoverDecorPlan = {
    clearanceRight: 0, editorialBadge: null, collageNote: null, collageTape: null, stickerBurst: null, spicyDiamond: null,
    midnightHalo: null, marketScallop: null, marketStamp: null, freshStroke: null, freshLeaf: null,
    handwrittenStroke: null, handwrittenTape: null, afternoonBlob: null,
  };
  switch (template) {
    case 'editorial': {
      const r = Math.min(40 * s, contentWidth * .14);
      plan.editorialBadge = { cx: c.right - r, cy: c.top + r, r };
      plan.clearanceRight = 2 * r + gap;
      break;
    }
    case 'collage': {
      const noteAngle = -.12;
      const rawW = 200 * s;
      const shrink = Math.min(1, (contentWidth * .62) / rawW);
      const noteW = rawW * shrink;
      const noteH = 80 * s * shrink;
      const ext = rotatedHalfExtents(noteW, noteH, noteAngle);
      plan.collageNote = { cx: c.right - ext.x, cy: c.top + ext.y, width: noteW, height: noteH, angle: noteAngle };
      plan.clearanceRight = 2 * ext.x + gap;
      const tapeW = 110 * s;
      const tapeH = 20 * s;
      const tapeAngle = -.06;
      const tapeExt = rotatedHalfExtents(tapeW, tapeH, tapeAngle);
      const tapeCy = Math.min(c.bottom - tapeExt.y, Math.max(c.top + tapeExt.y, frame.footerY + frame.footerHeight / 2));
      plan.collageTape = { cx: c.right - tapeExt.x, cy: tapeCy, width: tapeW, height: tapeH, angle: tapeAngle };
      break;
    }
    case 'sticker': {
      const outer = Math.min(78 * s, contentWidth * .16);
      plan.stickerBurst = { cx: c.right - outer, cy: c.top + outer, outer, inner: outer * (56 / 78) };
      plan.clearanceRight = 2 * outer + gap;
      break;
    }
    case 'spicy': {
      const half = 34 * s * Math.SQRT2;
      plan.spicyDiamond = { cx: c.right - half, cy: c.top + half, half };
      plan.clearanceRight = 2 * half + gap;
      break;
    }
    case 'midnight': {
      const r = Math.min(46 * s, contentWidth * .12);
      plan.midnightHalo = { cx: c.right - r, cy: c.top + r, r };
      plan.clearanceRight = 2 * r + gap;
      break;
    }
    case 'market': {
      plan.marketScallop = { radius: Math.min(width / 16, pad * .72), count: 8 };
      const half = 46 * s * Math.SQRT2;
      plan.marketStamp = { cx: c.right - half, cy: Math.max(tb.top + half, tb.bottom - half), half, angle: -.14 };
      plan.clearanceRight = 2 * half + gap;
      break;
    }
    case 'fresh': {
      plan.freshStroke = {
        x: c.left + 3 * s, y: frame.tagAtTop ? frame.tagRow.top + frame.tagRow.height + 10 * s : frame.tagRow.top - 8 * s,
        width: Math.min(150 * s, contentWidth * .3), lineWidth: 6 * s, amplitude: 4 * s,
      };
      const rx = Math.min(34 * s, contentWidth * .07);
      const ry = rx * (15 / 34);
      const angle = -.5;
      const ext = rotatedHalfExtents(rx * 2, ry * 2, angle);
      plan.freshLeaf = { cx: c.right - ext.x, cy: tb.bottom - ext.y, rx, ry, angle };
      plan.clearanceRight = 2 * ext.x + gap;
      break;
    }
    case 'handwritten': {
      plan.handwrittenStroke = {
        x: c.left + 2 * s, y: frame.tagAtTop ? frame.tagRow.top + frame.tagRow.height + 10 * s : frame.tagRow.top - 8 * s,
        width: Math.min(210 * s, contentWidth * .35), lineWidth: 4 * s, amplitude: 4 * s,
      };
      const tw = 26 * s;
      const th = 80 * s;
      const angle = .18;
      const ext = rotatedHalfExtents(tw, th, angle);
      plan.handwrittenTape = { cx: c.right - ext.x, cy: c.top + ext.y, width: tw, height: th, angle };
      plan.clearanceRight = 2 * ext.x + gap;
      break;
    }
    case 'afternoon': {
      const r = Math.min(width * .26, (c.bottom - c.top) * .22);
      plan.afternoonBlob = { cx: Math.max(r, width * .18), cy: c.bottom - r, r };
      break;
    }
    default: break;
  }
  plan.clearanceRight = Math.min(plan.clearanceRight, contentWidth * .5);
  return plan;
}