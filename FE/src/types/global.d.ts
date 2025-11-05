declare global {
  interface Window {
    DocEditor: {
      instances: {
        [key: string]: any;
      };
    };
    DocsAPI?: any;
  }
}

export {};
