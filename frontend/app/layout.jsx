import './globals.css';

export const metadata = {
  title: 'SUTRA-Corp | Hybrid Neuro-Symbolic Engine (PRANA-M + SUTRA-10M)',
  description: 'Zero-token exact memory vault, SI8 verification, 80/20 autonomous workers, Cloud DB & Auto-3D Lab',
  manifest: '/manifest.json',
};

export default function RootLayout({ children }) {
  return (
    <html lang="en">
      <head>
        <meta name="theme-color" content="#050914" />
        <link rel="manifest" href="/manifest.json" />
        <link rel="apple-touch-icon" href="/icons/icon-192.png" />
        <script src="/three.min.js" defer />
        <script src="/OrbitControls.js" defer />
      </head>
      <body>{children}</body>
    </html>
  );
}
