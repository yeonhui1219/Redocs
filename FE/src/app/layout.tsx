'use client';

import Script from 'next/script';
import { useDraftStore } from '@/store/draftStore';
import type { Metadata } from "next";
import { Geist, Geist_Mono } from "next/font/google";
import "./globals.css";

const geistSans = Geist({
  variable: "--font-geist-sans",
  subsets: ["latin"],
});

const geistMono = Geist_Mono({
  variable: "--font-geist-mono",
  subsets: ["latin"],
});

export default function RootLayout({
  children,
}: Readonly<{
  children: React.ReactNode;
}>) {
  const setScriptLoaded = useDraftStore((state) => state.setScriptLoaded);

  return (
    <html lang="en">
      <head>
        <Script
          src="http://localhost:8080/web-apps/apps/api/documents/api.js"
          strategy="afterInteractive"
          onLoad={() => {
            console.log('OnlyOffice API 스크립트 로드 완료');
            setScriptLoaded(true);
          }}
        />
      </head>
      <body
        className={`${geistSans.variable} ${geistMono.variable} antialiased`}
      >
        {children}
      </body>
    </html>
  );
}
