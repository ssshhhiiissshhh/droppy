import { Link } from "react-router-dom";

import { marketplaceLabel, type SubscriptionItem } from "@/api/client";
import { formatRub, priceDelta } from "@/lib/format";

import { PriceDeltaPill } from "./PriceDeltaPill";
import { ProductImage } from "./ProductImage";

interface Props {
  sub: SubscriptionItem;
}

export function ProductCard({ sub }: Props) {
  const delta = priceDelta(sub.last_price, sub.added_price);

  return (
    <Link
      to={`/products/${sub.id}`}
      className="flex gap-3 p-2.5 rounded-2xl bg-tg-bg border border-tg-secondary-bg active:opacity-70 transition"
    >
      <ProductImage
        marketplace={sub.marketplace}
        imageUrl={sub.image_url}
        className="w-14 h-14 rounded-xl flex-shrink-0"
        compact
      />

      <div className="flex-1 min-w-0 flex flex-col justify-center">
        <div className="flex items-start gap-1.5">
          <span className="mt-0.5 rounded bg-tg-secondary-bg px-1 py-0.5 text-[9px] text-tg-hint">
            {marketplaceLabel(sub.marketplace)}
          </span>
          <div className="text-[13px] font-medium leading-tight line-clamp-2">{sub.name}</div>
        </div>
        <div className="flex items-baseline gap-2 mt-1">
          <span className="text-[15px] font-medium">{formatRub(sub.last_price)}</span>
          <PriceDeltaPill delta={delta} />
        </div>
      </div>
    </Link>
  );
}
