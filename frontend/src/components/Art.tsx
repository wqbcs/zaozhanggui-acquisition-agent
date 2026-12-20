import type { IconName } from './Icon';
import { productArtKey, type ProductArtKey } from '../lib/productArt';

// 插画放在 public/art 下，用站点根路径引用：不占用打包体积，Node 端组件测试也不需要处理图片导入。
// 全套插画采用同一套视觉语言：深松绿 + 焦橙 + 米白三色孔版印刷 / 木刻质感。
const asset = (name: string) => `/art/${name}.webp`;

const productArt: Record<ProductArtKey, string> = {
  brisket: asset('dish-brisket'),
  sharing: asset('dish-sharing'),
  signature: asset('dish-signature'),
  tray: asset('dish-tray'),
  plum: asset('drink-plum'),
  lemon: asset('drink-lemon'),
};

const coverTemplateArt: Record<string, string> = {
  editorial: asset('tpl-editorial'),
  neon: asset('tpl-neon'),
  collage: asset('tpl-collage'),
  minimal: asset('tpl-minimal'),
  sticker: asset('tpl-sticker'),
  contrast: asset('tpl-contrast'),
  afternoon: asset('tpl-afternoon'),
  spicy: asset('tpl-spicy'),
  fresh: asset('tpl-fresh'),
  midnight: asset('tpl-midnight'),
  market: asset('tpl-market'),
  handwritten: asset('tpl-handwritten'),
};

export function productArtSrc(name: string): string {
  return productArt[productArtKey(name)];
}

export function templateArtSrc(id: string): string {
  return coverTemplateArt[id] ?? coverTemplateArt.editorial;
}

export function BrandMark() {
  return <img className="brand-mark" src={asset('brand-seal')} alt="" aria-hidden="true" draggable={false} />;
}

export function LoginHero() {
  return <div className="login-art" aria-hidden="true"><img className="login-art-image" src={asset('login-hero')} alt="" draggable={false} /><div className="art-caption">每个平台，一本经营账。</div></div>;
}

export function AssistantMascot({ className = 'assistant-mascot' }: { className?: string }) {
  return <img className={className} src={asset('assistant-mascot')} alt="" aria-hidden="true" draggable={false} />;
}

export function LedgerBadge() {
  return <img className="ledger-badge" src={asset('ledger-badge')} alt="" aria-hidden="true" draggable={false} />;
}

export function StorefrontArt({ className = '' }: { className?: string }) {
  return <img className={className} src={asset('storefront')} alt="" aria-hidden="true" draggable={false} />;
}

export function CampaignHero() {
  return <img className="acq-public-hero" src={asset('campaign-hero')} alt="" aria-hidden="true" draggable={false} />;
}

export function EmptyArt({ icon = 'receipt' }: { icon?: IconName }) {
  const src = icon === 'package' ? asset('empty-plate') : icon === 'spark' ? asset('empty-media') : asset('empty-ledger');
  return <img className="empty-art" src={src} alt="" aria-hidden="true" draggable={false} />;
}