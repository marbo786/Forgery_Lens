import type { Metadata } from 'next';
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
  src: './fonts/BebasNeue-Regular.ttf',
  variable: '--font-bebas',
  weight: '400',
  display: 'swap',
});

export const metadata: Metadata = {
  title: 'ForgeryLens | Receipt review',
  description: 'An AI341 research prototype for inspecting receipt images.',
};

export default function RootLayout({ children }: { children: ReactNode }) {
  return (
    <html lang="en" className={[inter.variable, display.variable].join(" ")}>
      <body><ScrollProvider>{children}</ScrollProvider></body>
    </html>
  );
}
import './hero.css';
import './studio.css';
