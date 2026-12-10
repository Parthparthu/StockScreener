import { motion } from 'framer-motion';

export function BackgroundScene({ status }) {
  const isScanning = status === 'scanning';

  return (
    <div
      aria-hidden="true"
      style={{
        position: 'fixed',
        inset: 0,
        zIndex: -1,
        pointerEvents: 'none',
        overflow: 'hidden',
        background: 'radial-gradient(circle at 50% 0%, #0d1526 0%, #060913 70%)',
      }}
    >
      {/* Top-left subtle teal ambient glow */}
      <motion.div
        animate={{
          opacity: isScanning ? 0.38 : 0.22,
          scale: isScanning ? 1.08 : 1,
        }}
        transition={{ duration: 0.9, ease: [0.16, 1, 0.3, 1] }}
        style={{
          position: 'absolute',
          top: '-18%',
          left: '-10%',
          width: '55vw',
          height: '55vw',
          maxWidth: '720px',
          maxHeight: '720px',
          borderRadius: '50%',
          background: 'radial-gradient(circle, rgba(0, 212, 170, 0.32) 0%, rgba(0, 212, 170, 0) 70%)',
          filter: 'blur(60px)',
        }}
      />

      {/* Bottom-right subtle indigo ambient glow */}
      <motion.div
        animate={{
          opacity: isScanning ? 0.34 : 0.2,
          scale: isScanning ? 1.05 : 1,
        }}
        transition={{ duration: 1.1, ease: [0.16, 1, 0.3, 1] }}
        style={{
          position: 'absolute',
          bottom: '-22%',
          right: '-10%',
          width: '52vw',
          height: '52vw',
          maxWidth: '680px',
          maxHeight: '680px',
          borderRadius: '50%',
          background: 'radial-gradient(circle, rgba(99, 102, 241, 0.3) 0%, rgba(99, 102, 241, 0) 70%)',
          filter: 'blur(64px)',
        }}
      />
    </div>
  );
}
