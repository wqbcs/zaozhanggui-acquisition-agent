export type ProductArtKey = 'brisket' | 'sharing' | 'signature' | 'plum' | 'lemon' | 'tray';

// Order matters: the first matching rule wins. Unknown dishes fall back to a neutral set-meal tray.
const rules: { key: ProductArtKey; pattern: RegExp }[] = [
  { key: 'brisket', pattern: /牛腩/ },
  { key: 'sharing', pattern: /双人|分享|两人|二人|情侣|家庭|聚餐/ },
  { key: 'plum', pattern: /酸梅/ },
  { key: 'lemon', pattern: /柠檬/ },
  { key: 'signature', pattern: /招牌饭|盖饭|卤肉饭|咖喱饭|炒饭/ },
];

export function productArtKey(name: string): ProductArtKey {
  return rules.find(rule => rule.pattern.test(name ?? ''))?.key ?? 'tray';
}