"use client";

import { useState } from "react";
import { ProductGrid } from "@/features/catalog/ProductGrid";
import type { Product } from "@/features/catalog/api";
import { SiteFooter, SiteMenu } from "@/features/site/SiteMenu";
import { Logo } from "@/shared/ui/Logo";

type Tab = "video" | "photo";

const STEPS = {
  video: [
    ["Выберите видео", "Посмотрите примеры и выберите сюжет, который нравится."],
    ["Загрузите фото", "Добавьте своё фото и заполните поля."],
    ["Получите ролик", "Готовое видео можно скачать или отправить близким."],
  ],
  photo: [
    ["Выберите фото", "Посмотрите примеры и выберите сюжет, который нравится."],
    ["Загрузите фото", "Добавьте своё фото и заполните поля."],
    ["Получите фото", "Готовое фото можно скачать или отправить близким."],
  ],
} as const;

const HERO = {
  video: {
    title: "Сделайте видео со своим лицом",
    lead: "Загрузите фото — и вы окажетесь героем готового сюжета. Видео можно скачать или подарить.",
    empty: "Скоро здесь появятся первые видео. Загляните чуть позже.",
  },
  photo: {
    title: "Сделайте фото со своим лицом",
    lead: "Загрузите фото — и вы окажетесь героем готового сюжета. Фото можно скачать или подарить.",
    empty: "Скоро здесь появятся первые фото. Загляните чуть позже.",
  },
} as const;

type Feed = { slug: string; name: string; items: Product[] };

function categoryFeeds(products: Product[]): Feed[] {
  const feeds: Feed[] = [];
  const bySlug = new Map<string, Feed>();
  for (const product of products) {
    if (!product.category_slug) continue;
    let feed = bySlug.get(product.category_slug);
    if (!feed) {
      feed = { slug: product.category_slug, name: product.category_name, items: [] };
      bySlug.set(product.category_slug, feed);
      feeds.push(feed);
    }
    feed.items.push(product);
  }
  return feeds;
}

function ofKind(products: Product[], tab: Tab): Product[] {
  return products.filter((product) => (product.kind === "photo" ? "photo" : "video") === tab);
}

function initialTab(): Tab {
  if (typeof window === "undefined") return "video";
  return new URLSearchParams(window.location.search).get("tab") === "foto" ? "photo" : "video";
}

function syncTab(tab: Tab) {
  if (typeof window === "undefined") return;
  const url = new URL(window.location.href);
  if (tab === "photo") url.searchParams.set("tab", "foto");
  else url.searchParams.delete("tab");
  window.history.replaceState(null, "", `${url.pathname}${url.search}${url.hash}`);
}

export function HomeView({ products }: { products: Product[] | null }) {
  const [tab, setTab] = useState<Tab>(initialTab);
  const visible = products ? ofKind(products, tab) : [];
  const feeds = categoryFeeds(visible);
  const copy = HERO[tab];

  function openTab(next: Tab) {
    setTab(next);
    syncTab(next);
  }

  return (
    <div className="mx-auto flex min-h-dvh max-w-site flex-col px-5 md:px-8">
      <header className="relative z-10 flex items-center justify-between py-5 text-sm font-semibold">
        <a href="/" className="text-lead"><Logo /></a>
        <SiteMenu />
      </header>

      <main className="flex-1">
        <section className="pt-6 pb-10 md:pt-12 md:pb-14">
          <p className="eyebrow">Вы — в главной роли</p>
          <h1 className="mt-3 font-display text-display leading-heading md:text-hero">
            {copy.title}
          </h1>
          <p className="mt-4 text-base leading-normal text-muted md:mt-6 md:max-w-intro">
            {copy.lead}
          </p>
          <div
            role="tablist"
            aria-label="Тип сюжета"
            className="mt-8 flex gap-2 md:mt-10"
          >
            <TabButton selected={tab === "video"} onClick={() => openTab("video")}>
              Видео
            </TabButton>
            <TabButton selected={tab === "photo"} onClick={() => openTab("photo")}>
              Фото
            </TabButton>
          </div>
          <ol aria-label="Как это работает" className="mt-8 grid gap-4 md:mt-10 md:grid-cols-3 md:gap-8">
            {STEPS[tab].map(([title, text], i) => (
              <li key={title} className="flex gap-3">
                <span className="grid size-7 flex-none place-items-center rounded-pill border-control border-ink text-caption font-semibold">
                  {i + 1}
                </span>
                <div>
                  <p className="font-semibold">{title}</p>
                  <p className="mt-0.5 text-sm text-muted">{text}</p>
                </div>
              </li>
            ))}
          </ol>
        </section>

        {products === null ? (
          <section className="scroll-mt-4 border-t border-line pt-6 pb-12">
            <EmptyCatalog text="Сюжеты временно недоступны. Обновите страницу чуть позже." />
          </section>
        ) : feeds.length === 0 ? (
          <section className="scroll-mt-4 border-t border-line pt-6 pb-12">
            <EmptyCatalog text={copy.empty} />
          </section>
        ) : (
          feeds.map((feed) => (
            <section
              key={feed.slug}
              id={feed.slug}
              className="scroll-mt-4 border-t border-line pt-6 pb-12"
            >
              <h2 className="pb-4 font-display text-section">{feed.name}</h2>
              <ProductGrid products={feed.items} showKind={false} />
            </section>
          ))
        )}
      </main>

      <SiteFooter />
    </div>
  );
}

function TabButton({
  selected,
  onClick,
  children,
}: {
  selected: boolean;
  onClick: () => void;
  children: string;
}) {
  return (
    <button
      type="button"
      role="tab"
      aria-selected={selected}
      onClick={onClick}
      className={
        selected
          ? "rounded-pill border-2 border-ink bg-ink px-4 py-2 text-sm font-semibold text-paper"
          : "rounded-pill border-2 border-ink px-4 py-2 text-sm font-semibold"
      }
    >
      {children}
    </button>
  );
}

function EmptyCatalog({ text }: { text: string }) {
  return (
    <div className="grid grid-cols-2 gap-3 md:grid-cols-4">
      <div className="col-span-2 flex aspect-story flex-col items-center justify-center gap-3 rounded-media bg-media px-6 text-center md:col-span-1">
        <svg viewBox="0 0 24 24" aria-hidden className="size-8 fill-none stroke-current text-muted" strokeWidth="1.5" strokeLinecap="round" strokeLinejoin="round">
          <rect x="3" y="5" width="14" height="14" rx="2" />
          <path d="M17 10l4-2.5v9L17 14" />
        </svg>
        <p className="text-sm text-muted">{text}</p>
      </div>
    </div>
  );
}
