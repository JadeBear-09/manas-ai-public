"use client";

import { ChakraColumn } from "@/components/Chakra";
import { LinkButton, gunaColor } from "@/components/ui";
import { useContent } from "@/lib/content";

export default function Landing() {
  const { bundle, t } = useContent();
  if (!bundle) return null;
  const count = bundle.questionnaire.items.length;

  return (
    <div className="animate-rise">
      <section className="relative mx-auto max-w-2xl pt-6 text-center sm:pt-14">
        {/* The seven chakra glyphs, decoration only: a row on small screens, a column beside the hero on wide ones. */}
        <ChakraColumn direction="row" size={30} className="mb-8 justify-center gap-2.5 lg:hidden" />
        <ChakraColumn
          size={38}
          className="absolute top-4 -right-20 hidden gap-3 opacity-80 lg:flex xl:-right-28"
        />
        <ChakraColumn
          size={38}
          className="absolute top-4 -left-20 hidden gap-3 opacity-80 lg:flex xl:-left-28"
        />
        <p className="text-sm font-medium tracking-wide text-accent">{t("landing.eyebrow")}</p>
        <h1 className="mt-4 font-serif text-4xl leading-[1.1] tracking-tight sm:text-6xl">{t("landing.title")}</h1>
        <p className="mx-auto mt-6 max-w-xl text-lg leading-relaxed text-muted">{t("landing.subtitle")}</p>
        <div className="mt-10 flex flex-col items-center gap-3">
          <LinkButton href="/begin" className="px-8 py-3.5 text-base">
            {t("landing.cta")}
          </LinkButton>
          <p className="text-sm text-muted">{t("landing.duration", { count })}</p>
        </div>
      </section>

      <section aria-label={bundle.gunas.map((g) => g.name).join(", ")} className="mx-auto mt-20 grid max-w-3xl gap-3 sm:grid-cols-3">
        {bundle.gunas.map((g) => (
          <div key={g.id} className="rounded-3xl border border-line bg-surface p-5">
            <div className="flex items-center gap-2">
              <span className={`size-2.5 rounded-full ${gunaColor[g.id] ?? "bg-primary"}`} />
              <p className="font-serif text-xl">{g.name}</p>
            </div>
            <p className="mt-2 text-sm leading-relaxed text-muted">{g.gist}</p>
          </div>
        ))}
      </section>

      <section className="mx-auto mt-20 max-w-3xl">
        <h2 className="text-center font-serif text-2xl">{t("landing.how_title")}</h2>
        <ol className="mt-8 grid gap-6 sm:grid-cols-3">
          {[1, 2, 3].map((n) => (
            <li key={n} className="text-center sm:text-left">
              <span className="font-serif text-3xl text-accent/80">{n}</span>
              <p className="mt-2 font-medium">{t(`landing.how_${n}_title`)}</p>
              <p className="mt-1 text-sm leading-relaxed text-muted">{t(`landing.how_${n}_body`, { count })}</p>
            </li>
          ))}
        </ol>
        <p className="mt-14 text-center text-sm text-muted">{t("landing.privacy_line")}</p>
      </section>
    </div>
  );
}
