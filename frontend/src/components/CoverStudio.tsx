import { useEffect, useRef, useState, type ChangeEvent } from 'react';
import { Icon } from './Icon';
import { templateArtSrc } from './Art';
import type { MediaCopy, MediaWork } from '../media';
import { canvasTextInset, fitSingleLine, layoutCoverFrame, layoutCoverText, planCoverDecor, type CoverBand, type CoverDecorPlan, type CoverFrameLayout } from '../lib/coverText';
import { analyzeReference, type ReferenceBlueprint } from '../lib/coverAnalysis';
import { cutoutImage } from '../lib/cutout';

type CoverPlatform = 'xhs' | 'douyin' | 'kuaishou' | 'shipinhao' | 'bilibili' | 'square' | 'dianping' | 'wechat';
type CoverTemplate = 'editorial' | 'neon' | 'collage' | 'minimal' | 'sticker' | 'contrast'
  | 'afternoon' | 'spicy' | 'fresh' | 'midnight' | 'market' | 'handwritten';
type ImageAsset = { file: File; url: string };
type Palette = { main: string; accent: string; paper: string; dark: boolean };
type Align = 'left' | 'center' | 'right';

const platforms: { id: CoverPlatform; label: string; size: string; width: number; height: number; usage: string }[] = [
  { id: 'xhs', label: '小红书', size: '3:4', width: 900, height: 1200, usage: '笔记封面' },
  { id: 'douyin', label: '抖音', size: '9:16', width: 900, height: 1600, usage: '视频封面' },
  { id: 'kuaishou', label: '快手', size: '9:16', width: 1080, height: 1920, usage: '视频封面' },
  { id: 'shipinhao', label: '视频号', size: '6:7', width: 1080, height: 1260, usage: '视频号封面' },
  { id: 'bilibili', label: 'B站', size: '16:9', width: 1600, height: 900, usage: '视频封面' },
  { id: 'dianping', label: '大众点评', size: '4:3', width: 1200, height: 900, usage: '门店头图' },
  { id: 'square', label: '方形', size: '1:1', width: 1080, height: 1080, usage: '朋友圈/头像' },
  { id: 'wechat', label: '公众号', size: '2.35:1', width: 1175, height: 500, usage: '首图横幅' },
];
const templates: { id: CoverTemplate; name: string; note: string; colors: Palette }[] = [
  { id: 'editorial', name: '杂志留白', note: '大标题 + 轻留白', colors: { main: '#ee6d3b', accent: '#f9d34e', paper: '#fff8ef', dark: false } },
  { id: 'neon', name: '夜市霓虹', note: '高饱和 + 发光字', colors: { main: '#b8f535', accent: '#fd4fa1', paper: '#191624', dark: true } },
  { id: 'collage', name: '拼贴手账', note: '贴纸 + 胶带 + 便签', colors: { main: '#e65c4f', accent: '#f4bd5a', paper: '#f4ead6', dark: false } },
  { id: 'minimal', name: '清爽菜单', note: '产品突出 + 小字信息', colors: { main: '#3a6c55', accent: '#ddad59', paper: '#f3f1e8', dark: false } },
  { id: 'sticker', name: '热门打卡', note: '圆章 + 夸张标题', colors: { main: '#ff705a', accent: '#72d8c3', paper: '#fff4e9', dark: false } },
  { id: 'contrast', name: '黑金招牌', note: '深底 + 金色焦点', colors: { main: '#d9aa5a', accent: '#f3e6c8', paper: '#1d2421', dark: true } },
  { id: 'afternoon', name: '午后奶油', note: '奶油底 + 柔光', colors: { main: '#c08a63', accent: '#f2d8b8', paper: '#fbf4e8', dark: false } },
  { id: 'spicy', name: '川辣红', note: '红底 + 大字冲击', colors: { main: '#d8332a', accent: '#ffd35c', paper: '#8d1d16', dark: true } },
  { id: 'fresh', name: '清爽果蔬', note: '白底 + 鲜绿点缀', colors: { main: '#3f8f5e', accent: '#c6e08a', paper: '#f7fbf4', dark: false } },
  { id: 'midnight', name: '深夜食堂', note: '藏蓝 + 暖黄灯', colors: { main: '#e0b463', accent: '#f6e3bb', paper: '#14202c', dark: true } },
  { id: 'market', name: '市集招牌', note: '牛皮纸 + 红章', colors: { main: '#b4452f', accent: '#e9c88b', paper: '#e7d9bd', dark: false } },
  { id: 'handwritten', name: '手写便签', note: '便签纸 + 手写感', colors: { main: '#c2572f', accent: '#f0c96a', paper: '#fdf3cf', dark: false } },
];
const fonts = [
  { id: 'system', name: '小灶黑体', family: '"PingFang SC", "Microsoft YaHei", sans-serif' },
  { id: 'serif', name: '宋体杂志', family: '"Songti SC", "STSong", serif' },
  { id: 'kai', name: '楷体手写', family: '"Kaiti SC", "STKaiti", "KaiTi", serif' },
  { id: 'heavy', name: '粗黑标题', family: '"Heiti SC", "PingFang SC", "Microsoft YaHei", sans-serif' },
  { id: 'mono', name: '像素等宽', family: 'ui-monospace, SFMono-Regular, Menlo, monospace' },
  { id: 'rounded', name: '圆润标题', family: '"Arial Rounded MT Bold", "PingFang SC", sans-serif' },
];
const templateBand: Record<CoverTemplate, 'top' | 'middle' | 'bottom'> = {
  editorial: 'top', neon: 'top', collage: 'top', minimal: 'top', sticker: 'top', contrast: 'middle',
  afternoon: 'top', spicy: 'middle', fresh: 'top', midnight: 'bottom', market: 'top', handwritten: 'top',
};
const templateAlign: Record<CoverTemplate, Align> = {
  editorial: 'left', neon: 'left', collage: 'left', minimal: 'left', sticker: 'left', contrast: 'center',
  afternoon: 'center', spicy: 'left', fresh: 'left', midnight: 'left', market: 'center', handwritten: 'left',
};

function readFile(file: File): Promise<string> {
  return new Promise((resolve, reject) => {
    const reader = new FileReader();
    reader.onload = () => resolve(String(reader.result));
    reader.onerror = () => reject(reader.error);
    reader.readAsDataURL(file);
  });
}
function loadImage(url: string): Promise<HTMLImageElement> {
  return new Promise((resolve, reject) => {
    const image = new Image();
    image.onload = () => resolve(image);
    image.onerror = () => reject(new Error('图片读取失败'));
    image.src = url;
  });
}
function clamp(value: number, min: number, max: number) { return Math.max(min, Math.min(max, value)); }
function fitCover(context: CanvasRenderingContext2D, image: HTMLImageElement, x: number, y: number, width: number, height: number, radius = 0) {
  const ratio = Math.max(width / image.width, height / image.height);
  const sourceWidth = width / ratio; const sourceHeight = height / ratio;
  const sourceX = (image.width - sourceWidth) / 2; const sourceY = (image.height - sourceHeight) / 2;
  context.save();
  if (radius) { context.beginPath(); context.roundRect(x, y, width, height, radius); context.clip(); }
  context.drawImage(image, sourceX, sourceY, sourceWidth, sourceHeight, x, y, width, height);
  context.restore();
}
function fitContain(context: CanvasRenderingContext2D, image: HTMLImageElement, x: number, y: number, width: number, height: number) {
  const ratio = Math.min(width / image.width, height / image.height);
  const drawWidth = image.width * ratio; const drawHeight = image.height * ratio;
  context.drawImage(image, x + (width - drawWidth) / 2, y + (height - drawHeight) / 2, drawWidth, drawHeight);
}
function roundRect(context: CanvasRenderingContext2D, x: number, y: number, width: number, height: number, radius: number) {
  context.beginPath(); context.roundRect(x, y, width, height, radius);
}

export function CoverStudio({ copy, onCopyChange, onGenerated }: { copy: MediaCopy; onCopyChange: (next: MediaCopy) => void; onGenerated: (work: MediaWork) => void }) {
  const canvasRef = useRef<HTMLCanvasElement>(null);
  const objectUrls = useRef(new Set<string>());
  const [platform, setPlatform] = useState<CoverPlatform>('xhs');
  const [template, setTemplate] = useState<CoverTemplate>('editorial');
  const [fontId, setFontId] = useState('system');
  const [fontFile, setFontFile] = useState<File | null>(null);
  const [background, setBackground] = useState<ImageAsset | null>(null);
  const [subject, setSubject] = useState<ImageAsset | null>(null);
  const [reference, setReference] = useState<ImageAsset | null>(null);
  const [blueprint, setBlueprint] = useState<ReferenceBlueprint | null>(null);
  const [useBlueprint, setUseBlueprint] = useState(true);
  const [cutout, setCutout] = useState<{ url: string; ratio: number } | null>(null);
  const [cutoutUse, setCutoutUse] = useState(true);
  const [tolerance, setTolerance] = useState(30);
  const [cutting, setCutting] = useState(false);
  const [referenceInfo, setReferenceInfo] = useState('上传参考图后，会分析文字热区、主体位置、配色层次与明暗关系');
  const [busy, setBusy] = useState(false);
  const [notice, setNotice] = useState('');
  const [resultUrl, setResultUrl] = useState('');
  const selectedPlatform = platforms.find(item => item.id === platform) ?? platforms[0];
  const selectedTemplate = templates.find(item => item.id === template) ?? templates[0];
  const selectedFont = fontId === 'uploaded' ? { family: 'XiaozaoUploadedFont' } : (fonts.find(item => item.id === fontId) ?? fonts[0]);
  const activeBlueprint = useBlueprint ? blueprint : null;
  const colors = activeBlueprint?.palette ?? selectedTemplate.colors;
  const subjectUrl = cutoutUse && cutout ? cutout.url : subject?.url;

  useEffect(() => () => objectUrls.current.forEach(url => URL.revokeObjectURL(url)), []);
  useEffect(() => {
    if (!fontFile) return;
    let cancelled = false;
    void readFile(fontFile).then(async url => {
      if (cancelled) return;
      const face = new FontFace('XiaozaoUploadedFont', `url(${url})`);
      await face.load();
      if (!cancelled) { document.fonts.add(face); setFontId('uploaded'); }
    }).catch(() => setNotice('字体文件读取失败，已继续使用默认字体。'));
    return () => { cancelled = true; };
  }, [fontFile]);
  useEffect(() => { void drawCover(); }, [platform, template, fontId, copy.title, copy.selling_points, copy.price_text, background?.url, subjectUrl, colors.main, colors.accent, colors.paper, activeBlueprint?.title_band, activeBlueprint?.title_align, activeBlueprint?.subject_side]);

  async function drawCover() {
    const canvas = canvasRef.current;
    if (!canvas) return;
    const width = selectedPlatform.width; const height = selectedPlatform.height;
    canvas.width = width; canvas.height = height;
    const context = canvas.getContext('2d');
    if (!context) return;
    context.clearRect(0, 0, width, height);
    const scale = width / 900;
    const pad = Math.round(Math.max(28, Math.min(72, width * .065)));
    const band = activeBlueprint?.title_band ?? templateBand[template];
    const align = activeBlueprint?.title_align ?? templateAlign[template];
    const frame = layoutCoverFrame({ width, height, pad, scale, band });
    const decor = planCoverDecor({ template, frame, band, scale, width, pad });
    if (background) {
      try {
        const image = await loadImage(background.url);
        fitCover(context, image, 0, 0, width, height);
        const alpha = (activeBlueprint?.overlay_alpha ?? (colors.dark ? 34 : 16)) / 100;
        context.fillStyle = colors.dark ? `rgba(12,16,14,${alpha})` : `rgba(255,248,239,${alpha * .5})`;
        context.fillRect(0, 0, width, height);
      } catch { drawBackdrop(context, width, height, pad, colors, template, decor); }
    } else drawBackdrop(context, width, height, pad, colors, template, decor);
    const side = activeBlueprint?.subject_side;
    const image = subjectUrl ? await loadImage(subjectUrl).catch(() => null) : null;
    if (image) {
      const cutoutMode = cutoutUse && !!cutout;
      let imageWidth: number; let imageHeight: number; let imageX: number; let imageY: number;
      if (side === 'left') { imageWidth = width * .45; imageHeight = height * .66; imageX = pad * .6; imageY = (height - imageHeight) / 2; }
      else if (side === 'right') { imageWidth = width * .45; imageHeight = height * .66; imageX = width - imageWidth - pad * .6; imageY = (height - imageHeight) / 2; }
      else if (side === 'center') { imageWidth = width * .72; imageHeight = height * .5; imageX = width * .14; imageY = height * .34; }
      else if (selectedPlatform.id === 'bilibili' || selectedPlatform.id === 'dianping') { imageWidth = width * .45; imageHeight = height * .82; imageX = width - imageWidth - pad; imageY = height * .09; }
      else { imageWidth = width * .72; imageHeight = height * .52; imageX = width * .14; imageY = height * .36; }
      context.save();
      context.shadowColor = 'rgba(0,0,0,.24)'; context.shadowBlur = 26 * scale; context.shadowOffsetY = 14 * scale;
      if (cutoutMode) fitContain(context, image, imageX, imageY, imageWidth, imageHeight);
      else fitCover(context, image, imageX, imageY, imageWidth, imageHeight, 22 * scale);
      context.restore();
      if (template === 'collage' || template === 'sticker' || template === 'market') { context.fillStyle = colors.accent; context.globalAlpha = .9; context.fillRect(imageX - 12 * scale, imageY + 20 * scale, 6 * scale, imageHeight * .7); context.globalAlpha = 1; }
    }
    drawTypography(context, { width, height, pad, scale, colors, template,
      band, align,
      ink: activeBlueprint?.text_color ?? (colors.dark ? '#fff9e9' : '#1d2822'), family: selectedFont.family, text: copy, frame, decor });
    decorate(context, { width, height, pad, scale, colors, template, family: selectedFont.family, align, band, price: copy.price_text, frame, decor });
    setResultUrl(canvas.toDataURL('image/png'));
  }
  function drawBackdrop(context: CanvasRenderingContext2D, width: number, height: number, pad: number, colors: Palette, mode: CoverTemplate, decor: CoverDecorPlan) {
    const gradient = context.createLinearGradient(0, 0, width, height);
    if (mode === 'neon' || mode === 'midnight') { gradient.addColorStop(0, colors.paper); gradient.addColorStop(1, '#2a2135'); }
    else if (mode === 'spicy') { gradient.addColorStop(0, '#a8241b'); gradient.addColorStop(1, colors.paper); }
    else { gradient.addColorStop(0, colors.paper); gradient.addColorStop(.62, colors.paper); gradient.addColorStop(1, colors.main); }
    context.fillStyle = gradient; context.fillRect(0, 0, width, height);
    if (mode === 'market') { context.fillStyle = colors.accent; context.globalAlpha = .35; for (let y = 0; y < height; y += 7 * (width / 900)) context.fillRect(0, y, width, 1.4 * (width / 900)); context.globalAlpha = 1; }
    else if (mode === 'handwritten') { context.strokeStyle = 'rgba(120,110,80,.28)'; context.lineWidth = 1.6 * (width / 900); for (let y = height * .22; y < height * .95; y += 46 * (width / 900)) { context.beginPath(); context.moveTo(pad * .6, y); context.lineTo(width - pad * .6, y); context.stroke(); } }
    else if (mode === 'fresh') {
      const radius = Math.min(width * .22, height * .3); const cx = Math.min(width * .82, width - radius); const cy = Math.max(radius, height * .16);
      context.fillStyle = colors.accent; context.globalAlpha = .4; context.beginPath(); context.arc(cx, cy, radius, 0, Math.PI * 2); context.fill(); context.globalAlpha = 1;
    }
    else { context.globalAlpha = colors.dark ? .15 : .09; context.strokeStyle = colors.accent; context.lineWidth = Math.max(2, width / 200); for (let x = -height; x < width + height; x += width / 8) { context.beginPath(); context.moveTo(x, 0); context.lineTo(x + height, height); context.stroke(); } context.globalAlpha = 1; }
    if (mode === 'midnight') { const bar = Math.min(height * .09, pad * .8); context.fillStyle = '#0b1420'; context.fillRect(0, 0, width, bar); context.fillRect(0, height - bar, width, bar); }
    if (mode === 'spicy') { context.strokeStyle = colors.accent; context.lineWidth = 3 * (width / 900); roundRect(context, pad * .5, pad * .5, width - pad, height - pad, 8); context.stroke(); }
    if (decor.afternoonBlob) { const blob = decor.afternoonBlob; context.fillStyle = colors.accent; context.globalAlpha = .55; context.beginPath(); context.arc(blob.cx, blob.cy, blob.r, 0, Math.PI * 2); context.fill(); context.globalAlpha = 1; }
  }
  function drawTypography(context: CanvasRenderingContext2D, options: { width: number; height: number; pad: number; scale: number; colors: Palette; template: CoverTemplate; band: CoverBand; align: Align; ink: string; family: string; text: MediaCopy; frame: CoverFrameLayout; decor: CoverDecorPlan }) {
    const { width, height, scale, colors, template: mode, band, align, ink, family, text, frame, decor } = options;
    const wide = selectedPlatform.id === 'bilibili' || selectedPlatform.id === 'dianping' || selectedPlatform.id === 'wechat';
    const baseSize = Math.round(Math.min(width * (wide ? .075 : .105), height * (wide ? .13 : .072)));
    const usableLeft = frame.content.left;
    const usableRight = frame.content.right - decor.clearanceRight;
    const maxWidth = Math.max(40, usableRight - usableLeft);
    const title = text.title || '今天吃点好的';
    const description = text.selling_points || '现点现做 · 热气上桌 · 一口就记住';
    const titleWeight = mode === 'spicy' || mode === 'neon' ? 900 : 800;
    const layout = layoutCoverText(context, {
      title, description, maxWidth,
      boxTop: frame.textBox.top, boxBottom: frame.textBox.bottom, band,
      titleSize: baseSize, titleMaxLines: wide ? 2 : 3, titleWeight,
      descSize: 24 * scale, descMaxLines: 2, descWeight: 500, family,
    });
    context.textBaseline = 'top';
    context.textAlign = align === 'center' ? 'center' : align === 'right' ? 'right' : 'left';
    const anchorX = align === 'center' ? (usableLeft + usableRight) / 2 : align === 'right' ? usableRight : usableLeft;
    if (mode === 'neon') { context.shadowColor = colors.accent; context.shadowBlur = 22 * scale; }
    if (mode === 'midnight') { context.shadowColor = 'rgba(224,180,99,.55)'; context.shadowBlur = 18 * scale; }
    context.font = `${titleWeight} ${layout.title.fontSize}px ${family}`;
    if (mode === 'sticker' || mode === 'market') { context.lineWidth = Math.max(3, layout.title.fontSize * .06); context.strokeStyle = colors.dark ? '#101613' : '#fffdf5'; context.lineJoin = 'round'; }
    layout.title.lines.forEach((line, index) => {
      const y = layout.title.top + index * layout.title.lineHeight;
      const x = align === 'left' ? anchorX + canvasTextInset(context, line) : anchorX;
      if (mode === 'sticker' || mode === 'market') context.strokeText(line, x, y);
      context.fillStyle = ink; context.fillText(line, x, y);
    });
    context.shadowBlur = 0;
    if (mode === 'spicy') {
      const barWidth = Math.min(maxWidth, 120 * scale);
      context.fillStyle = colors.accent;
      context.fillRect(align === 'left' ? anchorX : align === 'right' ? anchorX - barWidth : anchorX - barWidth / 2, layout.title.top + layout.title.height + 2 * scale, barWidth, 5 * scale);
    }
    context.font = `500 ${layout.description.fontSize}px ${family}`;
    context.fillStyle = colors.dark ? 'rgba(233,240,224,.86)' : 'rgba(60,74,64,.82)';
    layout.description.lines.forEach((line, index) => {
      const y = layout.description.top + index * layout.description.lineHeight;
      const x = align === 'left' ? anchorX + canvasTextInset(context, line) : anchorX;
      context.fillText(line, x, y);
    });
  }
  function decorate(context: CanvasRenderingContext2D, options: { width: number; height: number; pad: number; scale: number; colors: Palette; template: CoverTemplate; family: string; align: Align; band: CoverBand; price: string; frame: CoverFrameLayout; decor: CoverDecorPlan }) {
    const { width, height, scale, colors, template: mode, family, price, frame, decor } = options;
    const s = scale;
    const content = frame.content;
    const contentWidth = content.right - content.left;
    const rowTop = frame.tagRow.top;
    const rowHeight = frame.tagRow.height;
    const tagHeight = frame.tagHeight;
    const tagTop = rowTop + (rowHeight - tagHeight) / 2;
    context.textAlign = 'left'; context.textBaseline = 'middle';
    const tagLabel = mode === 'market' ? '今日市集' : mode === 'fresh' ? '新鲜现做' : mode === 'midnight' ? '夜宵营业中' : mode === 'afternoon' ? '下午茶时间' : selectedPlatform.id === 'xhs' ? '小店今日份' : '本地好味道';
    const tagText = fitSingleLine(context, tagLabel, { maxWidth: Math.max(20 * s, contentWidth * .4 - 34 * s), fontSize: 19 * s, weight: 700, family });
    const tagWidth = Math.min(contentWidth * .4, 34 * s + tagText.width);
    context.fillStyle = colors.main;
    roundRect(context, content.left, tagTop, tagWidth, tagHeight, tagHeight / 2); context.fill();
    context.fillStyle = colors.dark ? '#121815' : '#fffaf0';
    context.font = `700 ${tagText.fontSize}px ${family}`;
    context.fillText(tagText.text, content.left + 17 * s, tagTop + tagHeight / 2 + 1);
    const trimmedPrice = price.replace(/\s+/g, ' ').trim();
    if (trimmedPrice) {
      const maxPill = Math.max(40 * s, Math.min(contentWidth * .55, contentWidth - tagWidth - frame.gap));
      const priceText = fitSingleLine(context, trimmedPrice, { maxWidth: Math.max(20 * s, maxPill - 36 * s), fontSize: 24 * s, weight: 800, family });
      if (priceText.text) {
        const priceWidth = Math.min(maxPill, priceText.width + 36 * s);
        const priceX = content.right - priceWidth;
        context.fillStyle = colors.accent;
        roundRect(context, priceX, rowTop, priceWidth, rowHeight, rowHeight / 2); context.fill();
        context.fillStyle = colors.dark ? '#171d19' : '#33261c';
        context.font = `800 ${priceText.fontSize}px ${family}`;
        context.fillText(priceText.text, priceX + 18 * s, rowTop + rowHeight / 2 + 1);
      }
    }
    const footer = fitSingleLine(context, 'XIAOZAO / FOOD NOTE', { maxWidth: contentWidth * .95, fontSize: frame.footerFontSize, weight: 600, family, minFontSize: 9 });
    context.font = `600 ${footer.fontSize}px ${family}`;
    context.fillStyle = colors.dark ? 'rgba(255,249,233,.6)' : 'rgba(60,74,64,.55)';
    context.fillText(footer.text, content.left, frame.footerY + frame.footerHeight / 2);
    const badgeText = (value: string, x: number, y: number, size: number, maxWidth: number, color: string, weight = 900) => {
      const fitted = fitSingleLine(context, value, { maxWidth, fontSize: size, weight, family, minFontSize: 9 });
      if (!fitted.text) return;
      context.font = `${weight} ${fitted.fontSize}px ${family}`;
      context.fillStyle = color; context.textAlign = 'center'; context.textBaseline = 'middle';
      context.fillText(fitted.text, x, y);
      context.textAlign = 'left';
    };
    if (mode === 'minimal') { context.strokeStyle = colors.main; context.lineWidth = 2 * s; roundRect(context, options.pad * .55, options.pad * .55, width - options.pad * 1.1, height - options.pad * 1.1, 4); context.stroke(); }
    if (mode === 'contrast') {
      context.strokeStyle = colors.main; context.lineWidth = 2 * s; roundRect(context, options.pad * .5, options.pad * .5, width - options.pad, height - options.pad, 2); context.stroke();
      context.lineWidth = .8 * s; roundRect(context, options.pad * .72, options.pad * .72, width - options.pad * 1.44, height - options.pad * 1.44, 2); context.stroke();
    }
    if (decor.editorialBadge) { const badge = decor.editorialBadge; context.fillStyle = colors.accent; context.beginPath(); context.arc(badge.cx, badge.cy, badge.r, 0, Math.PI * 2); context.fill(); badgeText('好吃', badge.cx, badge.cy + 1 * s, 17 * s, badge.r * 1.5, '#1d2822'); }
    if (decor.collageNote) {
      const note = decor.collageNote;
      context.save(); context.translate(note.cx, note.cy); context.rotate(note.angle);
      context.fillStyle = '#fffdf5'; context.shadowColor = 'rgba(0,0,0,.14)'; context.shadowBlur = 10 * s;
      roundRect(context, -note.width / 2, -note.height / 2, note.width, note.height, 4 * s); context.fill(); context.shadowBlur = 0;
      badgeText('今日开饭！', 0, 0, Math.min(23 * s, note.height * .42), Math.max(10, note.width - 20 * s), colors.main, 800);
      context.restore();
    }
    if (decor.collageTape) { const tape = decor.collageTape; context.save(); context.translate(tape.cx, tape.cy); context.rotate(tape.angle); context.fillStyle = 'rgba(255,255,255,.5)'; context.fillRect(-tape.width / 2, -tape.height / 2, tape.width, tape.height); context.restore(); }
    if (decor.stickerBurst) {
      const burst = decor.stickerBurst; context.fillStyle = colors.accent; context.beginPath();
      for (let index = 0; index < 16; index += 1) { const angle = (index / 16) * Math.PI * 2; const radius = index % 2 ? burst.inner : burst.outer; const x = burst.cx + Math.cos(angle) * radius; const y = burst.cy + Math.sin(angle) * radius; if (index === 0) context.moveTo(x, y); else context.lineTo(x, y); }
      context.closePath(); context.fill();
      badgeText('人气', burst.cx, burst.cy + 1 * s, 20 * s, burst.inner * 1.5, '#2a201a');
    }
    if (decor.spicyDiamond) {
      const diamond = decor.spicyDiamond; const side = diamond.half * Math.SQRT2;
      context.save(); context.translate(diamond.cx, diamond.cy); context.rotate(Math.PI / 4);
      context.fillStyle = '#ffe7c9'; context.fillRect(-side / 2, -side / 2, side, side);
      badgeText('辣', 0, 1 * s, side * .45, side * .72, '#a8241b');
      context.restore();
    }
    if (decor.midnightHalo) { const halo = decor.midnightHalo; context.fillStyle = colors.main; context.globalAlpha = .18; context.beginPath(); context.arc(halo.cx, halo.cy, halo.r, 0, Math.PI * 2); context.fill(); context.globalAlpha = 1; }
    if (decor.marketScallop) { const scallop = decor.marketScallop; const step = width / scallop.count; context.fillStyle = colors.main; for (let index = 0; index < scallop.count; index += 1) { context.beginPath(); context.arc(step * index + step / 2, 0, scallop.radius, 0, Math.PI); context.fill(); } }
    if (decor.marketStamp) {
      const stamp = decor.marketStamp; const side = stamp.half * Math.SQRT2;
      context.save(); context.translate(stamp.cx, stamp.cy); context.rotate(stamp.angle);
      context.strokeStyle = colors.main; context.lineWidth = 3 * s; context.strokeRect(-side / 2, -side / 2, side, side);
      badgeText('现做', 0, -side * .2, 22 * s, side * .8, colors.main);
      badgeText('热卖', 0, side * .2, 22 * s, side * .8, colors.main);
      context.restore();
    }
    if (decor.freshStroke) {
      const stroke = decor.freshStroke; const amp = stroke.amplitude;
      context.strokeStyle = colors.main; context.lineWidth = stroke.lineWidth; context.lineCap = 'round'; context.beginPath();
      context.moveTo(stroke.x, stroke.y);
      context.bezierCurveTo(stroke.x + stroke.width * .25, stroke.y - amp, stroke.x + stroke.width * .45, stroke.y + amp, stroke.x + stroke.width * .62, stroke.y);
      context.quadraticCurveTo(stroke.x + stroke.width * .82, stroke.y - amp, stroke.x + stroke.width, stroke.y);
      context.stroke(); context.lineCap = 'butt';
    }
    if (decor.freshLeaf) { const leaf = decor.freshLeaf; context.fillStyle = colors.accent; context.globalAlpha = .8; context.beginPath(); context.ellipse(leaf.cx, leaf.cy, leaf.rx, leaf.ry, leaf.angle, 0, Math.PI * 2); context.fill(); context.globalAlpha = 1; }
    if (decor.handwrittenStroke) {
      const stroke = decor.handwrittenStroke; const amp = stroke.amplitude;
      context.strokeStyle = colors.main; context.lineWidth = stroke.lineWidth; context.lineCap = 'round'; context.beginPath();
      context.moveTo(stroke.x, stroke.y);
      context.quadraticCurveTo(stroke.x + stroke.width * .25, stroke.y - amp, stroke.x + stroke.width * .5, stroke.y);
      context.quadraticCurveTo(stroke.x + stroke.width * .75, stroke.y + amp, stroke.x + stroke.width, stroke.y);
      context.stroke(); context.lineCap = 'butt';
    }
    if (decor.handwrittenTape) { const tape = decor.handwrittenTape; context.save(); context.translate(tape.cx, tape.cy); context.rotate(tape.angle); context.fillStyle = 'rgba(255,255,255,.55)'; context.fillRect(-tape.width / 2, -tape.height / 2, tape.width, tape.height); context.restore(); }
  }
  async function setAsset(event: ChangeEvent<HTMLInputElement>, setter: (asset: ImageAsset | null) => void) {
    const file = event.target.files?.[0]; event.target.value = '';
    if (!file) return;
    if (!file.type.startsWith('image/')) { setNotice('请上传 JPG、PNG 或 WebP 图片。'); return; }
    const url = URL.createObjectURL(file); objectUrls.current.add(url); setter({ file, url }); setNotice('');
  }
  async function analyzeReferenceFile(event: ChangeEvent<HTMLInputElement>) {
    const file = event.target.files?.[0]; event.target.value = '';
    if (!file) return;
    if (!file.type.startsWith('image/')) { setNotice('参考图需要是图片文件。'); return; }
    const url = URL.createObjectURL(file); objectUrls.current.add(url); setReference({ file, url });
    try {
      const next = analyzeReference(await loadImage(url));
      setBlueprint(next); setUseBlueprint(true);
      setReferenceInfo(next.summary);
      setNotice('已按参考图分析版式：文字热区、主体位置与配色已应用到封面。');
    } catch { setReferenceInfo('参考图读取失败，仍可使用模板生成。'); }
  }
  async function runCutout(nextTolerance = tolerance) {
    if (!subject || cutting) return;
    setCutting(true); setNotice('正在本地抠图：识别背景、保留主体并羽化边缘…');
    try {
      const image = await loadImage(subject.url);
      const result = await cutoutImage(image, nextTolerance);
      if (cutout) URL.revokeObjectURL(cutout.url);
      setCutout({ url: result.url, ratio: result.foreground_ratio });
      setCutoutUse(true);
      setNotice(result.foreground_ratio < .05 || result.foreground_ratio > .96
        ? '抠图完成，但主体占比异常，可能背景与主体颜色接近；可调抠图强度后重试。'
        : `抠图完成，主体约占画面 ${(result.foreground_ratio * 100).toFixed(0)}%。`);
    } catch { setNotice('抠图失败，请换一张背景更干净的图，或使用透明底 PNG。'); }
    finally { setCutting(false); }
  }
  function clearCutout() { if (cutout) URL.revokeObjectURL(cutout.url); setCutout(null); setCutoutUse(true); }
  async function generate() {
    const canvas = canvasRef.current; if (!canvas || busy) return;
    setBusy(true); setNotice('正在整理画面并导出 PNG…');
    await new Promise(resolve => setTimeout(resolve, 160));
    const output = canvas.toDataURL('image/png'); setResultUrl(output);
    const work: MediaWork = { id: `local-cover-${crypto.randomUUID()}`, kind: 'image', status: 'succeeded', can_retry: false, progress: null, error: null, created_at: new Date().toISOString(), assets: [], output_url: output, cover_url: null, title: copy.title.trim() || '小灶封面', selling_points: copy.selling_points, price_text: copy.price_text };
    onGenerated(work); setNotice('封面已生成，可以在下方预览并下载。'); setBusy(false);
  }
  const densityMax = activeBlueprint ? Math.max(activeBlueprint.density.top, activeBlueprint.density.middle, activeBlueprint.density.bottom, .001) : 1;
  return <div className="cover-studio">
    <div className="cover-studio-intro"><div><span className="eyebrow">本地封面工作室</span><h2>做一张更像你店的封面</h2><p>8 种平台尺寸、12 套餐饮模板；上传参考图会分析文字热区与主体位置，上传菜品图可本地自动抠图。</p></div><span className="cover-local-badge"><Icon name="shield" size={15} />本地处理</span></div>
    <div className="cover-platforms" role="radiogroup" aria-label="发布平台">{platforms.map(item => <button type="button" key={item.id} className={platform === item.id ? 'active' : ''} onClick={() => setPlatform(item.id)}><strong>{item.label}</strong><span>{item.size}</span><small>{item.usage}</small></button>)}</div>
    <div className="cover-template-row"><div className="cover-section-label"><strong>视觉模板</strong><span>{templates.length} 套餐饮构图</span></div><div className="cover-template-grid">{templates.map(item => <button type="button" key={item.id} className={`cover-template cover-template-${item.id} ${template === item.id ? 'active' : ''}`} onClick={() => setTemplate(item.id)}><img className="cover-template-thumb" src={templateArtSrc(item.id)} alt="" loading="lazy" draggable={false} /><strong>{item.name}</strong><small>{item.note}</small></button>)}</div></div>
    <div className="cover-analysis">
      <div className="cover-analysis-upload">
        <label><span>参考封面图</span><small>{referenceInfo}</small><span className="cover-upload"><Icon name="spark" size={16} />上传并分析版式<input type="file" accept="image/jpeg,image/png,image/webp" onChange={event => void analyzeReferenceFile(event)} /></span></label>
        {reference && <img className="cover-reference-thumb" src={reference.url} alt="参考封面缩略图" />}
      </div>
      {activeBlueprint ? <div className="cover-analysis-result">
        <div className="cover-analysis-swatches">{activeBlueprint.swatches.map(color => <span key={color} style={{ background: color }} title={color} />)}</div>
        <div className="cover-analysis-bands">
          {(['top', 'middle', 'bottom'] as const).map(band => <div key={band}><span>{band === 'top' ? '上' : band === 'middle' ? '中' : '下'}</span><i style={{ width: `${Math.max(4, (activeBlueprint.density[band] / densityMax) * 100)}%` }} /><em>{Math.round(activeBlueprint.density[band] * 100)}%</em></div>)}
        </div>
        <p>{activeBlueprint.summary}</p>
        <label className="cover-analysis-toggle"><input type="checkbox" checked={useBlueprint} onChange={event => setUseBlueprint(event.target.checked)} />按参考图版式与配色生成</label>
      </div> : <div className="cover-analysis-hint"><strong>参考图会分析什么</strong><ul><li>文字热区：标题更可能在上/中/下哪一段</li><li>排版与对齐：左对齐、居中或右对齐</li><li>主体位置：菜品在左、右还是铺满</li><li>配色层次：背景色、主色、点缀色与明暗</li></ul></div>}
    </div>
    <div className="cover-fields"><label><span>背景图</span><small>可选，自动裁切成平台比例</small><span className="cover-upload"><Icon name="plus" size={16} />{background ? '更换背景图' : '上传背景图'}<input type="file" accept="image/jpeg,image/png,image/webp" onChange={event => void setAsset(event, setBackground)} /></span></label>
      <label><span>主体图（菜品/商品）</span><small>{cutout ? `已抠图，主体占 ${(cutout.ratio * 100).toFixed(0)}%` : '适合白底或纯色背景的商品图'}</small><span className="cover-upload"><Icon name="plus" size={16} />{subject ? '更换主体图' : '上传主体图'}<input type="file" accept="image/jpeg,image/png,image/webp" onChange={event => { void setAsset(event, setSubject); clearCutout(); }} /></span></label>
      <div className="cover-cutout"><span>自动抠图</span>{subject ? <><button type="button" className="button button-secondary cover-cutout-button" disabled={cutting} onClick={() => void runCutout()}><Icon name="spark" size={15} />{cutting ? '抠图中…' : cutout ? '重新抠图' : '一键抠图'}</button>
        {cutout && <><label className="cover-cutout-slider">强度<input type="range" min={10} max={80} value={tolerance} onChange={event => setTolerance(Number(event.target.value))} onMouseUp={() => void runCutout()} onTouchEnd={() => void runCutout()} /></label><label className="cover-cutout-toggle"><input type="checkbox" checked={cutoutUse} onChange={event => setCutoutUse(event.target.checked)} />使用抠图结果</label></>}</> : <small>先上传主体图，抠图在浏览器本地完成，不上传服务器。</small>}</div>
    </div>
    <div className="cover-copy-grid"><label>标题文案<input maxLength={40} value={copy.title} placeholder="例如：来一份招牌双人餐" onChange={event => onCopyChange({ ...copy, title: event.target.value })} /></label><label>价格贴纸<input maxLength={30} value={copy.price_text} placeholder="例如：双人餐 59.9 元" onChange={event => onCopyChange({ ...copy, price_text: event.target.value })} /></label><label className="cover-copy-wide">副标题与卖点<textarea rows={2} maxLength={150} value={copy.selling_points} placeholder="现点现做 · 热气上桌 · 一口就记住" onChange={event => onCopyChange({ ...copy, selling_points: event.target.value })} /></label></div>
    <div className="cover-font-row"><label><span>标题字体</span><select value={fontId === 'uploaded' ? 'system' : fontId} onChange={event => setFontId(event.target.value)}>{fonts.map(font => <option key={font.id} value={font.id}>{font.name}</option>)}</select></label><label><span>上传字体</span><span className="cover-upload cover-upload-inline">{fontFile ? fontFile.name : 'TTF / OTF 字体'}<input type="file" accept=".ttf,.otf,.woff,.woff2" onChange={event => setFontFile(event.target.files?.[0] ?? null)} /></span></label><button type="button" className="button button-primary cover-generate" disabled={!copy.title.trim() || busy} onClick={() => void generate()}><Icon name="spark" size={17} />{busy ? '正在生成…' : '生成这张封面'}</button></div>
    {notice && <p className="cover-notice" role="status">{notice}</p>}
    <div className="cover-canvas-wrap"><canvas ref={canvasRef} aria-label="封面预览" />{cutout && <img className="cover-cutout-preview" src={cutoutUse ? cutout.url : subject?.url} alt="主体抠图预览" />}{resultUrl && <a className="button button-secondary cover-download" href={resultUrl} download={`xiaozao-${platform}.png`}><Icon name="download" size={16} />下载 PNG</a>}</div>
  </div>;
}