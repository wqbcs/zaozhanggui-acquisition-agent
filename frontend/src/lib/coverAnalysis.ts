/** 浏览器本地参考图版式分析：颜色分层、文字热区、主体位置与明暗关系。 */

export type Palette = { main: string; accent: string; paper: string; dark: boolean };
export type TitleBand = 'top' | 'middle' | 'bottom';
export type TitleAlign = 'left' | 'center' | 'right';
export type SubjectSide = 'left' | 'right' | 'center' | 'none';
export interface ReferenceBlueprint {
  palette: Palette;
  swatches: string[];
  title_band: TitleBand;
  title_align: TitleAlign;
  subject_side: SubjectSide;
  text_color: string;
  overlay_alpha: number;
  density: { top: number; middle: number; bottom: number };
  summary: string;
  aspect: number;
}

const clamp = (value: number, min: number, max: number) => Math.max(min, Math.min(max, value));
const hex = (value: number) => clamp(Math.round(value), 0, 255).toString(16).padStart(2, '0');
const toHex = (color: number[]) => `#${hex(color[0])}${hex(color[1])}${hex(color[2])}`;
const luminance = (color: number[]) => color[0] * .299 + color[1] * .587 + color[2] * .114;
const saturation = (color: number[]) => {
  const max = Math.max(...color); const min = Math.min(...color);
  return max === 0 ? 0 : (max - min) / max;
};
function distance(a: number[], b: number[]) {
  const r = a[0] - b[0]; const g = a[1] - b[1]; const b2 = a[2] - b[2];
  return Math.sqrt(r * r * .3 + g * g * .59 + b2 * b2 * .11);
}
function quantize(samples: number[][], k: number) {
  if (!samples.length) return { centers: [[128, 128, 128]], counts: [1] };
  const average = [0, 0, 0];
  samples.forEach(pixel => { average[0] += pixel[0]; average[1] += pixel[1]; average[2] += pixel[2]; });
  const centers: number[][] = [average.map(value => value / samples.length)];
  while (centers.length < k) {
    let best = samples[0]; let bestDistance = -1;
    for (let index = 0; index < samples.length; index += 3) {
      const pixel = samples[index];
      const nearest = Math.min(...centers.map(center => distance(pixel, center)));
      if (nearest > bestDistance) { bestDistance = nearest; best = pixel; }
    }
    centers.push([...best]);
  }
  const counts = new Array(centers.length).fill(0);
  for (let round = 0; round < 6; round += 1) {
    const sums = centers.map(() => [0, 0, 0]); counts.fill(0);
    samples.forEach(pixel => {
      let target = 0; let bestDistance = Infinity;
      centers.forEach((center, index) => { const value = distance(pixel, center); if (value < bestDistance) { bestDistance = value; target = index; } });
      sums[target][0] += pixel[0]; sums[target][1] += pixel[1]; sums[target][2] += pixel[2]; counts[target] += 1;
    });
    sums.forEach((sum, index) => { if (counts[index]) centers[index] = sum.map(value => value / counts[index]); });
  }
  const order = centers.map((_, index) => index).sort((a, b) => counts[b] - counts[a]);
  return { centers: order.map(index => centers[index]), counts: order.map(index => counts[index]) };
}

export function analyzeReference(image: HTMLImageElement): ReferenceBlueprint {
  const maxSide = 200;
  const scale = Math.min(1, maxSide / Math.max(image.width, image.height));
  const width = Math.max(8, Math.round(image.width * scale));
  const height = Math.max(8, Math.round(image.height * scale));
  const canvas = document.createElement('canvas');
  canvas.width = width; canvas.height = height;
  const context = canvas.getContext('2d', { willReadFrequently: true });
  if (!context) throw new Error('浏览器无法读取参考图');
  context.drawImage(image, 0, 0, width, height);
  const pixels = context.getImageData(0, 0, width, height).data;
  const lum = new Float32Array(width * height);
  const sat = new Float32Array(width * height);
  for (let index = 0; index < width * height; index += 1) {
    const offset = index * 4;
    const color = [pixels[offset], pixels[offset + 1], pixels[offset + 2]];
    lum[index] = luminance(color) / 255;
    sat[index] = saturation(color);
  }
  // 文字热区：水平方向明显的高频变化 + 局部对比，按三档汇总。
  const bands = [0, 0, 0]; const bandCounts = [0, 0, 0];
  const bandColumns = [[0, 0, 0], [0, 0, 0], [0, 0, 0]];
  for (let y = 2; y < height - 2; y += 1) {
    const band = y < height / 3 ? 0 : y < (height * 2) / 3 ? 1 : 2;
    for (let x = 2; x < width - 2; x += 1) {
      const index = y * width + x;
      const horizontal = Math.abs(lum[index + 2] - lum[index - 2]);
      const vertical = Math.abs(lum[index + width * 2] - lum[index - width * 2]);
      const local = Math.abs(lum[index] - lum[index + width] ) + Math.abs(lum[index] - lum[index + 1]);
      const score = horizontal * 2.2 + vertical * .6 + local * .8;
      if (score > .18) { bands[band] += 1; bandColumns[band][x < width / 3 ? 0 : x < (width * 2) / 3 ? 1 : 2] += 1; }
      bandCounts[band] += 1;
    }
  }
  const density = { top: bands[0] / Math.max(1, bandCounts[0]), middle: bands[1] / Math.max(1, bandCounts[1]), bottom: bands[2] / Math.max(1, bandCounts[2]) };
  const maxDensity = Math.max(density.top, density.middle, density.bottom);
  const title_band: TitleBand = maxDensity < .02 ? 'top' : density.top >= density.middle && density.top >= density.bottom ? 'top' : density.bottom >= density.middle ? 'bottom' : 'middle';
  const columns = bandColumns[title_band === 'top' ? 0 : title_band === 'middle' ? 1 : 2];
  const columnTotal = columns[0] + columns[1] + columns[2] || 1;
  const title_align: TitleAlign = columns[2] / columnTotal > .45 ? 'right' : columns[0] / columnTotal > .45 ? 'left' : 'center';
  // 颜色分层
  const samples: number[][] = [];
  for (let index = 0; index < width * height; index += 4) {
    const offset = index * 4;
    samples.push([pixels[offset], pixels[offset + 1], pixels[offset + 2]]);
  }
  const { centers, counts } = quantize(samples, 5);
  const weighted = centers.map((color, index) => ({ color, share: counts[index] / Math.max(1, samples.length) }));
  const border: number[][] = [];
  for (let x = 0; x < width; x += 2) { border.push([pixels[(x) * 4], pixels[(x) * 4 + 1], pixels[(x) * 4 + 2]]); border.push([pixels[((height - 1) * width + x) * 4], pixels[((height - 1) * width + x) * 4 + 1], pixels[((height - 1) * width + x) * 4 + 2]]); }
  for (let y = 0; y < height; y += 2) { border.push([pixels[(y * width) * 4], pixels[(y * width) * 4 + 1], pixels[(y * width) * 4 + 2]]); border.push([pixels[(y * width + width - 1) * 4], pixels[(y * width + width - 1) * 4 + 1], pixels[(y * width + width - 1) * 4 + 2]]); }
  const paperColor = border.reduce((sum, color) => [sum[0] + color[0], sum[1] + color[1], sum[2] + color[2]], [0, 0, 0]).map(value => value / Math.max(1, border.length));
  const dark = luminance(paperColor) < 118;
  const vivid = [...weighted].sort((a, b) => (saturation(b.color) * .6 + b.share * .4) - (saturation(a.color) * .6 + a.share * .4));
  const mainColor = (vivid[0]?.color ?? paperColor).map(value => clamp(value, 12, 243));
  const accentColor = [...weighted]
    .filter(item => distance(item.color, mainColor) > 45)
    .sort((a, b) => (saturation(b.color) * .7 + distance(b.color, paperColor) / 441 * .3) - (saturation(a.color) * .7 + distance(a.color, paperColor) / 441 * .3))[0]?.color
    ?? mainColor.map(value => 255 - value);
  const paper = dark ? toHex([22, 26, 24]) : toHex(paperColor.map(value => value * .82 + 255 * .18));
  const text_color = Math.abs(luminance(paperColor) - 255) > Math.abs(luminance(paperColor)) ? '#fff9e9' : '#1d2822';
  // 主体位置：排除文字热区后，饱和度与细节更集中的一列。
  const sideScore = [0, 0, 0];
  for (let y = 0; y < height; y += 2) for (let x = 0; x < width; x += 2) {
    const index = y * width + x;
    const column = x < width / 3 ? 0 : x < (width * 2) / 3 ? 1 : 2;
    sideScore[column] += sat[index] * 1.6 + Math.abs(lum[index] - lum[Math.min(index + 1, lum.length - 1)]) * 3;
  }
  const maxSideScore = Math.max(...sideScore);
  const subject_side: SubjectSide = maxSideScore < width * height * .03 ? 'none' : sideScore[0] === maxSideScore ? 'left' : sideScore[2] === maxSideScore ? 'right' : 'center';
  const overlay_alpha = dark ? 34 : density.top + density.bottom > .12 ? 38 : 18;
  const swatches = weighted.slice(0, 5).map(item => toHex(item.color));
  const bandLabels: Record<TitleBand, string> = { top: '上方', middle: '中部', bottom: '下方' };
  const alignLabels: Record<TitleAlign, string> = { left: '左对齐', center: '居中', right: '右对齐' };
  const subjectLabels: Record<SubjectSide, string> = { left: '左侧', right: '右侧', center: '中部', none: '未识别到明显主体' };
  const summary = `标题热区在${bandLabels[title_band]}、${alignLabels[title_align]}；主体在${subjectLabels[subject_side]}；${dark ? '深色' : '浅色'}底，文字用${text_color === '#fff9e9' ? '亮色' : '深色'}。`;
  return {
    palette: { main: toHex(mainColor), accent: toHex(accentColor), paper, dark },
    swatches, title_band, title_align, subject_side, text_color, overlay_alpha, density, summary,
    aspect: image.width / image.height,
  };
}