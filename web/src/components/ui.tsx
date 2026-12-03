import Link from "next/link";
import type { ButtonHTMLAttributes, ReactNode } from "react";

const base =
  "inline-flex items-center justify-center gap-2 rounded-full px-6 py-3 text-[15px] font-medium transition duration-300 ease-[var(--ease-calm)] disabled:cursor-not-allowed disabled:opacity-40";
const variants = {
  primary: "bg-primary text-primary-ink shadow-sm hover:brightness-110 active:scale-[0.98]",
  quiet: "text-ink hover:bg-surface-2",
  outline: "border border-line bg-surface text-ink hover:border-ink/30",
};

type Variant = keyof typeof variants;

export function Button({
  variant = "primary",
  className = "",
  ...props
}: ButtonHTMLAttributes<HTMLButtonElement> & { variant?: Variant }) {
  return <button type="button" className={`${base} ${variants[variant]} ${className}`} {...props} />;
}

export function LinkButton({
  href,
  children,
  variant = "primary",
  className = "",
}: {
  href: string;
  children: ReactNode;
  variant?: Variant;
  className?: string;
}) {
  return (
    <Link href={href} className={`${base} ${variants[variant]} ${className}`}>
      {children}
    </Link>
  );
}

export const gunaColor: Record<string, string> = {
  sattva: "bg-sattva",
  rajas: "bg-rajas",
  tamas: "bg-tamas",
};

export const gunaText: Record<string, string> = {
  sattva: "text-sattva",
  rajas: "text-rajas",
  tamas: "text-tamas",
};
