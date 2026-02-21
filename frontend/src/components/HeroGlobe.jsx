import { useRef, useMemo, useEffect, useState } from "react";
import { Canvas, useFrame } from "@react-three/fiber";
import * as THREE from "three";
import gsap from "gsap";
import { ScrollTrigger } from "gsap/ScrollTrigger";

gsap.registerPlugin(ScrollTrigger);

/**
 * A slowly rotating wireframe icosphere — used as the Landing page hero background.
 * Interactive: hover to enlarge + spin faster, scroll to scale up via GSAP ScrollTrigger.
 */

function WireGlobe({ hovered }) {
  const meshRef = useRef();
  const points = useMemo(() => {
    const pts = [];
    const count = 200;
    for (let i = 0; i < count; i++) {
      const phi = Math.acos(2 * Math.random() - 1);
      const theta = 2 * Math.PI * Math.random();
      const r = 3;
      pts.push(
        new THREE.Vector3(
          r * Math.sin(phi) * Math.cos(theta),
          r * Math.sin(phi) * Math.sin(theta),
          r * Math.cos(phi)
        )
      );
    }
    return pts;
  }, []);

  // Build edges between nearby points
  const lineGeometry = useMemo(() => {
    const positions = [];
    for (let i = 0; i < points.length; i++) {
      for (let j = i + 1; j < points.length; j++) {
        if (points[i].distanceTo(points[j]) < 1.3) {
          positions.push(
            points[i].x, points[i].y, points[i].z,
            points[j].x, points[j].y, points[j].z
          );
        }
      }
    }
    const geo = new THREE.BufferGeometry();
    geo.setAttribute(
      "position",
      new THREE.Float32BufferAttribute(positions, 3)
    );
    return geo;
  }, [points]);

  const dotGeometry = useMemo(() => {
    const geo = new THREE.BufferGeometry();
    const positions = points.flatMap((p) => [p.x, p.y, p.z]);
    geo.setAttribute(
      "position",
      new THREE.Float32BufferAttribute(positions, 3)
    );
    return geo;
  }, [points]);

  // Smoothly animate rotation speed and internal scale based on hover
  const targetSpeed = useRef({ y: 0.25, x: 0.06 });
  const currentSpeed = useRef({ y: 0.25, x: 0.06 });

  useEffect(() => {
    if (hovered) {
      targetSpeed.current = { y: 0.55, x: 0.15 };
    } else {
      targetSpeed.current = { y: 0.25, x: 0.06 };
    }
  }, [hovered]);

  useFrame((_, delta) => {
    if (!meshRef.current) return;

    // Lerp rotation speed for a smooth transition
    currentSpeed.current.y += (targetSpeed.current.y - currentSpeed.current.y) * 0.05;
    currentSpeed.current.x += (targetSpeed.current.x - currentSpeed.current.x) * 0.05;

    meshRef.current.rotation.y += delta * currentSpeed.current.y;
    meshRef.current.rotation.x += delta * currentSpeed.current.x;
  });

  return (
    <group ref={meshRef}>
      {/* Wireframe connections */}
      <lineSegments geometry={lineGeometry}>
        <lineBasicMaterial
          color="#32e0c4"
          transparent
          opacity={0.30}
          depthWrite={false}
        />
      </lineSegments>

      {/* Dots at each node */}
      <points geometry={dotGeometry}>
        <pointsMaterial
          color="#05d5fa"
          size={0.06}
          transparent
          opacity={0.8}
          sizeAttenuation
        />
      </points>

      {/* Core wireframe sphere */}
      <mesh>
        <icosahedronGeometry args={[2.95, 2]} />
        <meshBasicMaterial
          wireframe
          color="#ff2a6d"
          transparent
          opacity={0.35}
        />
      </mesh>
    </group>
  );
}

export default function HeroGlobe({ className }) {
  const wrapperRef = useRef(null);
  const [hovered, setHovered] = useState(false);

  // ── Hover: scale up with a springy GSAP tween ──
  useEffect(() => {
    const el = wrapperRef.current;
    if (!el) return;

    if (hovered) {
      gsap.to(el, {
        scale: 1.08,
        duration: 0.5,
        ease: "elastic.out(1, 0.4)",
      });
    } else {
      gsap.to(el, {
        scale: 1,
        duration: 0.6,
        ease: "elastic.out(1, 0.5)",
      });
    }
  }, [hovered]);

  // ── Scroll: scale the globe larger as user scrolls down ──
  useEffect(() => {
    const el = wrapperRef.current;
    if (!el) return;

    const ctx = gsap.context(() => {
      gsap.fromTo(
        el,
        { scale: 0.85 },
        {
          scale: 1.25,
          ease: "none",
          scrollTrigger: {
            trigger: el,
            start: "top bottom",   // animation starts when top of globe hits bottom of viewport
            end: "bottom top",     // animation ends when bottom of globe leaves top of viewport
            scrub: 1.2,            // smooth 1.2s lag behind scroll
          },
        }
      );
    }, el);

    return () => ctx.revert();
  }, []);

  return (
    <div
      ref={wrapperRef}
      className={className}
      onMouseEnter={() => setHovered(true)}
      onMouseLeave={() => setHovered(false)}
      style={{ willChange: "transform", cursor: "pointer" }}
    >
      <Canvas
        camera={{ position: [0, 0, 7], fov: 50 }}
        gl={{ alpha: true, antialias: true }}
        style={{ background: "transparent" }}
      >
        <ambientLight intensity={0.15} />
        <WireGlobe hovered={hovered} />
      </Canvas>
    </div>
  );
}
