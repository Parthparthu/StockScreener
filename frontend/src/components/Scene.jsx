import { useRef, useMemo } from 'react';
import { Canvas, useFrame } from '@react-three/fiber';
import { Points, PointMaterial } from '@react-three/drei';
import * as THREE from 'three';

// 3D Particles that gently float and react to scanning status
function ParticleField({ count = 2000, scanning }) {
  const ref = useRef();
  
  // Generate random positions for particles in a sphere
  const positions = useMemo(() => {
    const p = new Float32Array(count * 3);
    for (let i = 0; i < count; i++) {
      const radius = 10 + Math.random() * 20;
      const theta = 2 * Math.PI * Math.random();
      const phi = Math.acos(2 * Math.random() - 1);
      
      p[i * 3] = radius * Math.sin(phi) * Math.cos(theta);
      p[i * 3 + 1] = radius * Math.sin(phi) * Math.sin(theta);
      p[i * 3 + 2] = radius * Math.cos(phi);
    }
    return p;
  }, [count]);

  useFrame((state, delta) => {
    if (!ref.current) return;
    
    // Base rotation
    const baseSpeed = 0.05;
    // Faster rotation when scanning
    const targetSpeed = scanning ? 0.8 : baseSpeed;
    
    // Smoothly interpolate rotation speed
    ref.current.rotation.y += delta * targetSpeed;
    ref.current.rotation.x += delta * (targetSpeed * 0.5);
    
    // Gentle floating effect
    ref.current.position.y = Math.sin(state.clock.elapsedTime * 0.5) * 0.5;
  });

  return (
    <group rotation={[0, 0, Math.PI / 4]}>
      <Points ref={ref} positions={positions} stride={3} frustumCulled={false}>
        <PointMaterial
          transparent
          color={scanning ? "#00d4aa" : "#6366f1"}
          size={0.08}
          sizeAttenuation={true}
          depthWrite={false}
          blending={THREE.AdditiveBlending}
          opacity={0.6}
        />
      </Points>
    </group>
  );
}

export function BackgroundScene({ status }) {
  const isScanning = status === 'scanning';

  return (
    <div style={{ position: 'fixed', top: 0, left: 0, width: '100%', height: '100%', zIndex: -1, pointerEvents: 'none' }}>
      <Canvas camera={{ position: [0, 0, 15], fov: 60 }}>
        <color attach="background" args={['#0a0e1a']} />
        <ambientLight intensity={0.5} />
        <ParticleField count={3000} scanning={isScanning} />
      </Canvas>
      {/* Vignette overlay to blend 3D edges with UI */}
      <div 
        style={{ 
          position: 'absolute', 
          inset: 0, 
          background: 'radial-gradient(circle, transparent 20%, #0a0e1a 120%)',
          pointerEvents: 'none' 
        }} 
      />
    </div>
  );
}
