import Image from "next/image";

export function BrandIdentity({ wordmarkClassName }: { wordmarkClassName?: string }) {
  return (
    <>
      <Image src="/brand/churnbrief-mark.png" alt="" width={36} height={23} className="brand-mark" unoptimized />
      <span className={wordmarkClassName} translate="no">Churn<span className="brand-wordmark-tail">Brief</span></span>
    </>
  );
}
