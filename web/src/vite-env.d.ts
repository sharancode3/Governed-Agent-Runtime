/// <reference types="vite/client" />

interface ImportMetaEnv {
  readonly VITE_API_BASE_URL?: string;
  readonly VITE_GAR_DEMO_IDENTITY?: string;
}

interface ImportMeta {
  readonly env: ImportMetaEnv;
}
