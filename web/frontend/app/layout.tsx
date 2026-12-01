import type { Metadata, Viewport } from 'next';
import localFont from 'next/font/local';
import type { ReactNode } from 'react';
import { ScrollProvider } from '@/components/scroll-provider';
import './globals.css';
import './header.css';

const inter = localFont({
  src: './fonts/inter-latin-variable.woff2',
  variable: '--font-inter',
  weight: '100 900',
  display: 'swap',
  preload: false,
});

const display = localFont({
  src: './fonts/BebasNeue-Regular.woff2',
  variable: '--font-bebas',
  weight: '400',
  display: 'swap',
});

const title = 'ForgeryLens | Receipt review';
const description = 'An AI341 research prototype for inspecting receipt images.';
const preview = { url: '/og.png', width: 1200, height: 630, alt: 'ForgeryLens: a fictional receipt under a lens' };

export const metadata: Metadata = {
  metadataBase: new URL('https://patient-cake-9531.marboo786.workers.dev'),
  title,
  description,
  openGraph: { type: 'website', siteName: 'ForgeryLens', title, description, images: [preview] },
  twitter: { card: 'summary_large_image', title, description, images: [preview.url] },
};

export const viewport: Viewport = { themeColor: '#0C0C0B' };

export default function RootLayout({ children }: { children: ReactNode }) {
  return (
    <html lang="en" className={[inter.variable, display.variable].join(" ")}>
      <body><ScrollProvider>{children}</ScrollProvider></body>
    </html>
  );
}
import './hero.css';
import './studio.css';
