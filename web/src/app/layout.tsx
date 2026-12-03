import type { Metadata, Viewport } from "next";
import localFont from "next/font/local";
import { Shell } from "@/components/Shell";
import { ContentProvider } from "@/lib/content";
import "./globals.css";

// Fonts are self-hosted (src/fonts, OFL-1.1, files from Fontsource) rather than fetched from Google Fonts at
// build time. Google sometimes answers with font URLs that have no file extension, which crashes the
// next/font/google build (seen on Vercel, 2026-11-29). Same faces, weights and subsets as before.
const inter = localFont({
  src: "../fonts/inter-latin-wght-normal.woff2",
  weight: "100 900",
  variable: "--font-inter",
  display: "swap",
});
const fraunces = localFont({
  src: "../fonts/fraunces-latin-wght-normal.woff2",
  weight: "100 900",
  variable: "--font-fraunces",
  display: "swap",
});
const devanagari = localFont({
  src: "../fonts/noto-sans-devanagari-devanagari-wght-normal.woff2",
  weight: "100 900",
  variable: "--font-devanagari",
  display: "swap",
});
// Tiro comes as two subset files per style; the browser takes each glyph from the first face that has it.
const sanskrit = localFont({
  src: [
    { path: "../fonts/tiro-devanagari-sanskrit-devanagari-400-normal.woff2", weight: "400", style: "normal" },
    { path: "../fonts/tiro-devanagari-sanskrit-devanagari-400-italic.woff2", weight: "400", style: "italic" },
  ],
  variable: "--font-sanskrit-face",
  display: "swap",
});
const sanskritLatin = localFont({
  src: [
    { path: "../fonts/tiro-devanagari-sanskrit-latin-400-normal.woff2", weight: "400", style: "normal" },
    { path: "../fonts/tiro-devanagari-sanskrit-latin-400-italic.woff2", weight: "400", style: "italic" },
  ],
  variable: "--font-sanskrit-latin",
  display: "swap",
});

export const metadata: Metadata = {
  title: "MANAS-AI · Manas Prakriti",
  description: "An AyurParam-powered reflection on your Ayurvedic mental constitution (Manas Prakriti).",
};

export const viewport: Viewport = {
  themeColor: [
    { media: "(prefers-color-scheme: light)", color: "#f5eee1" },
    { media: "(prefers-color-scheme: dark)", color: "#0e1320" },
  ],
};

// Applies the saved or system theme before first paint, so there is no flash.
const themeScript = `(() => { try {
  const saved = localStorage.getItem("manas.theme");
  const dark = saved ? saved === "dark" : matchMedia("(prefers-color-scheme: dark)").matches;
  document.documentElement.classList.toggle("dark", dark);
} catch {} })();`;

export default function RootLayout({ children }: Readonly<{ children: React.ReactNode }>) {
  return (
    <html
      lang="en"
      suppressHydrationWarning
      className={`${inter.variable} ${fraunces.variable} ${devanagari.variable} ${sanskrit.variable} ${sanskritLatin.variable}`}
    >
      <head>
        <script dangerouslySetInnerHTML={{ __html: themeScript }} />
      </head>
      <body className="bg-bg text-ink">
        <ContentProvider>
          <Shell>{children}</Shell>
        </ContentProvider>
      </body>
    </html>
  );
}
