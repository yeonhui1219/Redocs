// src/components/StyleManager.tsx
'use client';

import React from 'react';
import { useDraftStore } from '@/store/draftStore';
import { PanelType, PanelStyle } from '@/types';

const panelTypes: PanelType[] = ['drafting', 'editor', 'correction'];
const panelStyles: PanelStyle[] = ['default', 'card', 'compact'];

export default function StyleManager() {
  const { panelStyles: currentStyles, setPanelStyle } = useDraftStore();

  return (
    <div className="fixed bottom-4 right-4 bg-white p-4 rounded-lg shadow-lg border border-gray-200">
      <h3 className="text-lg font-bold mb-4">패널 스타일 관리</h3>
      <div className="space-y-4">
        {panelTypes.map((panelType) => (
          <div key={panelType}>
            <p className="text-sm font-semibold capitalize mb-2">{panelType} Panel</p>
            <div className="flex space-x-2">
              {panelStyles.map((style) => (
                <button
                  key={style}
                  onClick={() => setPanelStyle(panelType, style)}
                  className={`px-3 py-1 text-sm rounded-md transition-colors ${
                    currentStyles[panelType] === style
                      ? 'bg-blue-600 text-white font-semibold shadow-md'
                      : 'bg-gray-200 text-gray-700 hover:bg-gray-300'
                  }`}
                >
                  {style}
                </button>
              ))}
            </div>
          </div>
        ))}
      </div>
    </div>
  );
}
