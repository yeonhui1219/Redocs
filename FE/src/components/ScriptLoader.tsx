'use client';

import Script from 'next/script';
import { useDraftStore } from '@/store/draftStore';

export default function ScriptLoader() {
  const setScriptLoaded = useDraftStore((state) => state.setScriptLoaded);

  return (
                <Script
                  src="http://k13e109.p.ssafy.io:8082/web-apps/apps/api/documents/api.js"
                  strategy="afterInteractive"
                  onLoad={() => {
                    console.log('OnlyOffice API 스크립트 로드 완료');
                    setScriptLoaded(true);
                  }}
                />  );
}
