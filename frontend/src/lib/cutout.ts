/** 浏览器本地抠图：以边缘像素为背景种子做泛洪，再羽化边缘。不上传图片。 */

export interface CutoutResult { url: string; foreground_ratio: number; width: number; height: number }

const clamp = (value: number, min: number, max: number) => Math.max(min, Math.min(max, value));
function distance(r: number, g: number, b: number, color: number[]) {
  const dr = r - color[0]; const dg = g - color[1]; const db = b - color[2];
  return Math.sqrt(dr * dr * .3 + dg * dg * .59 + db * db * .11);
}
function backgroundCenters(data: Uint8ClampedArray, width: number, height: number) {
  const samples: number[][] = [];
  const push = (x: number, y: number) => { const offset = (y * width + x) * 4; samples.push([data[offset], data[offset + 1], data[offset + 2]]); };
  for (let x = 0; x < width; x += 2) { push(x, 0); push(x, height - 1); }
  for (let y = 0; y < height; y += 2) { push(0, y); push(width - 1, y); }
  const centers: number[][] = [];
  centers.push(samples.reduce((sum, color) => [sum[0] + color[0], sum[1] + color[1], sum[2] + color[2]], [0, 0, 0]).map(value => value / samples.length));
  while (centers.length < 4) {
    let best = samples[0]; let bestDistance = -1;
    samples.forEach(color => {
      const nearest = Math.min(...centers.map(center => distance(color[0], color[1], color[2], center)));
      if (nearest > bestDistance) { bestDistance = nearest; best = color; }
    });
    centers.push([...best]);
  }
  for (let round = 0; round < 4; round += 1) {
    const sums = centers.map(() => [0, 0, 0]); const counts = centers.map(() => 0);
    samples.forEach(color => {
      let target = 0; let bestDistance = Infinity;
      centers.forEach((center, index) => { const value = distance(color[0], color[1], color[2], center); if (value < bestDistance) { bestDistance = value; target = index; } });
      sums[target][0] += color[0]; sums[target][1] += color[1]; sums[target][2] += color[2]; counts[target] += 1;
    });
    sums.forEach((sum, index) => { if (counts[index]) centers[index] = sum.map(value => value / counts[index]); });
  }
  return centers;
}

export function cutoutImage(image: HTMLImageElement, tolerance = 30): Promise<CutoutResult> {
  const maxSide = 1100;
  const scale = Math.min(1, maxSide / Math.max(image.width, image.height));
  const width = Math.max(8, Math.round(image.width * scale));
  const height = Math.max(8, Math.round(image.height * scale));
  const threshold = 10 + clamp(tolerance, 0, 100) * 1.5;
  const canvas = document.createElement('canvas');
  canvas.width = width; canvas.height = height;
  const context = canvas.getContext('2d', { willReadFrequently: true });
  if (!context) return Promise.reject(new Error('浏览器无法处理图片'));
  context.drawImage(image, 0, 0, width, height);
  const imageData = context.getImageData(0, 0, width, height);
  const data = imageData.data;
  const centers = backgroundCenters(data, width, height);
  const total = width * height;
  const background = new Uint8Array(total);
  const queue = new Int32Array(total);
  let head = 0; let tail = 0;
  const visit = (index: number) => {
    if (background[index]) return;
    const offset = index * 4;
    let nearest = Infinity;
    for (let index2 = 0; index2 < centers.length; index2 += 1) { const value = distance(data[offset], data[offset + 1], data[offset + 2], centers[index2]); if (value < nearest) nearest = value; }
    if (nearest > threshold) return;
    background[index] = 1; queue[tail] = index; tail += 1;
  };
  for (let x = 0; x < width; x += 1) { visit(x); visit((height - 1) * width + x); }
  for (let y = 0; y < height; y += 1) { visit(y * width); visit(y * width + width - 1); }
  while (head < tail) {
    const index = queue[head]; head += 1;
    const x = index % width; const y = (index - x) / width;
    if (x > 0) visit(index - 1);
    if (x < width - 1) visit(index + 1);
    if (y > 0) visit(index - width);
    if (y < height - 1) visit(index + width);
  }
  const alpha = new Float32Array(total);
  let foreground = 0;
  for (let index = 0; index < total; index += 1) { alpha[index] = background[index] ? 0 : 255; if (!background[index]) foreground += 1; }
  // 两遍 3×3 羽化，避免锯齿硬边。
  let source = alpha;
  let target = new Float32Array(total);
  for (let pass = 0; pass < 2; pass += 1) {
    for (let y = 0; y < height; y += 1) for (let x = 0; x < width; x += 1) {
      let sum = 0; let count = 0;
      for (let dy = -1; dy <= 1; dy += 1) for (let dx = -1; dx <= 1; dx += 1) {
        const nx = x + dx; const ny = y + dy;
        if (nx < 0 || ny < 0 || nx >= width || ny >= height) continue;
        sum += source[ny * width + nx]; count += 1;
      }
      target[y * width + x] = sum / count;
    }
    const swap = source; source = target; target = swap;
  }
  if (source !== alpha) alpha.set(source);
  // 裁掉多余透明边，留 3% 边距。
  let left = width; let right = 0; let top = height; let bottom = 0;
  for (let y = 0; y < height; y += 1) for (let x = 0; x < width; x += 1) {
    if (alpha[y * width + x] < 24) continue;
    if (x < left) left = x; if (x > right) right = x; if (y < top) top = y; if (y > bottom) bottom = y;
  }
  if (right <= left || bottom <= top) { left = 0; right = width - 1; top = 0; bottom = height - 1; }
  const paddingX = Math.round((right - left) * .03); const paddingY = Math.round((bottom - top) * .03);
  left = clamp(left - paddingX, 0, width - 1); right = clamp(right + paddingX, 0, width - 1);
  top = clamp(top - paddingY, 0, height - 1); bottom = clamp(bottom + paddingY, 0, height - 1);
  const outputWidth = right - left + 1; const outputHeight = bottom - top + 1;
  const output = document.createElement('canvas');
  output.width = outputWidth; output.height = outputHeight;
  const outputContext = output.getContext('2d');
  if (!outputContext) return Promise.reject(new Error('浏览器无法输出图片'));
  const result = new ImageData(outputWidth, outputHeight);
  for (let y = 0; y < outputHeight; y += 1) for (let x = 0; x < outputWidth; x += 1) {
    const source = (y + top) * width + (x + left);
    const target = (y * outputWidth + x) * 4;
    result.data[target] = data[source * 4];
    result.data[target + 1] = data[source * 4 + 1];
    result.data[target + 2] = data[source * 4 + 2];
    result.data[target + 3] = Math.round(alpha[source]);
  }
  outputContext.putImageData(result, 0, 0);
  return new Promise((resolve, reject) => {
    output.toBlob(blob => {
      if (!blob) { reject(new Error('抠图结果导出失败')); return; }
      resolve({ url: URL.createObjectURL(blob), foreground_ratio: foreground / total, width: outputWidth, height: outputHeight });
    }, 'image/png');
  });
}