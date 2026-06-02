import { useEffect, useId, useState } from "react";

import type { SubscriptionItem } from "@/api/client";

interface Props {
  marketplace: SubscriptionItem["marketplace"];
  imageUrl: string | null;
  alt?: string;
  className: string;
  imageClassName?: string;
  compact?: boolean;
}

export function ProductImage({
  marketplace,
  imageUrl,
  alt = "",
  className,
  imageClassName = "object-cover",
  compact = false,
}: Props) {
  const [imageFailed, setImageFailed] = useState(false);

  useEffect(() => {
    setImageFailed(false);
  }, [imageUrl]);

  return (
    <div
      className={`${className} overflow-hidden bg-tg-secondary-bg flex items-center justify-center`}
    >
      {marketplace === "ozon" ? (
        <OzonPlaceholder compact={compact} />
      ) : imageUrl && !imageFailed ? (
        <img
          src={imageUrl}
          alt={alt}
          loading="lazy"
          className={`w-full h-full ${imageClassName}`}
          onError={() => setImageFailed(true)}
        />
      ) : (
        <GenericPlaceholder compact={compact} />
      )}
    </div>
  );
}

function OzonPlaceholder({ compact }: { compact: boolean }) {
  const gradientId = `ozon-gradient-${useId().replace(/:/g, "")}`;

  return (
    <svg
      viewBox="0 0 320 200"
      role="img"
      aria-label="Ozon"
      className="w-full h-full"
      preserveAspectRatio="xMidYMid slice"
    >
      <defs>
        <linearGradient id={gradientId} x1="0" y1="0" x2="1" y2="1">
          <stop offset="0%" stopColor="#005bff" />
          <stop offset="58%" stopColor="#1263ff" />
          <stop offset="100%" stopColor="#7b35f5" />
        </linearGradient>
      </defs>
      <rect width="320" height="200" fill={`url(#${gradientId})`} />
      <circle cx="278" cy="28" r="78" fill="#ffffff" fillOpacity="0.12" />
      <circle cx="39" cy="185" r="72" fill="#00c2ff" fillOpacity="0.22" />
      <circle cx="270" cy="184" r="32" fill="#ffffff" fillOpacity="0.08" />
      <path
        d="M-14 153C51 110 93 174 154 146C213 119 254 98 344 140V218H-14Z"
        fill="#ffffff"
        fillOpacity="0.09"
      />
      <text
        x="160"
        y={compact ? "119" : "114"}
        fill="#ffffff"
        fontFamily="Arial, sans-serif"
        fontSize={compact ? "62" : "58"}
        fontWeight="700"
        letterSpacing="-5"
        textAnchor="middle"
      >
        ozon
      </text>
      {!compact && (
        <text
          x="160"
          y="143"
          fill="#ffffff"
          fillOpacity="0.78"
          fontFamily="Arial, sans-serif"
          fontSize="12"
          fontWeight="700"
          letterSpacing="2.2"
          textAnchor="middle"
        >
          PRICE TRACKING
        </text>
      )}
    </svg>
  );
}

function GenericPlaceholder({ compact }: { compact: boolean }) {
  return (
    <svg
      viewBox="0 0 24 24"
      fill="none"
      stroke="currentColor"
      strokeWidth="1.5"
      className={`${compact ? "w-6 h-6" : "w-12 h-12"} text-tg-hint`}
    >
      <rect x="3" y="5" width="18" height="14" rx="2" />
      <circle cx="9" cy="11" r="1.5" />
      <path d="M3 17l5-5 4 4 3-3 6 6" />
    </svg>
  );
}
