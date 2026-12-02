/* eslint-disable react-hooks/immutability -- R3F updates the camera imperatively inside useFrame */
"use client";

import { Canvas, useFrame, useThree } from "@react-three/fiber";
import { useEffect, useMemo, useRef, useState } from "react";
import * as THREE from "three";

import type { World } from "@/lib/platformApi";
import { isBlocked, nearestInteractive, rotatedHalfExtents, type InteractiveProp, type WalkObstacle } from "@/lib/walkthrough";

const EYE = 1.62;
const BOUND = 8.5;

function parsePosition(value: string | [number, number, number]): [number, number, number] {
  if (Array.isArray(value)) return [value[0] || 0, value[1] || 0, value[2] || 0];
  const parts = value.trim().split(/\s+/).map(Number);
  return [parts[0] || 0, parts[1] || 0, parts[2] || 0];
}

function propSize(kind: string): [number, number, number] {
  if (kind === "wall") return [0.25, 3, 6];
  if (kind === "window") return [2.4, 1.4, 0.15];
  if (kind === "frame") return [1.2, 1.1, 0.12];
  if (kind === "bench") return [1.6, 0.45, 0.55];
  if (kind === "light") return [0.3, 0.3, 0.3];
  if (kind === "tree") return [0.6, 3.2, 0.6];
  return [0.8, 1.1, 0.8];
}

function Walker({
  obstacles,
  interactive,
}: {
  obstacles: WalkObstacle[];
  interactive: InteractiveProp[];
}) {
  const { camera, gl } = useThree();
  const keys = useRef(new Set<string>());
  const forward = useRef(new THREE.Vector3());
  const right = useRef(new THREE.Vector3());
  const listenerClock = useRef(0);
  const nearClock = useRef(0);
  const nearKey = useRef<string | null>(null);

  useEffect(() => {
    camera.position.set(0, EYE, 5.5);
    const down = (event: KeyboardEvent) => {
      if (["w", "a", "s", "d", "arrowup", "arrowdown", "arrowleft", "arrowright"].includes(event.key.toLowerCase())) {
        keys.current.add(event.key.toLowerCase());
        event.preventDefault();
      }
    };
    const up = (event: KeyboardEvent) => keys.current.delete(event.key.toLowerCase());
    const teleport = (event: Event) => {
      const detail = (event as CustomEvent<{ x: number; z: number }>).detail;
      camera.position.set(detail.x, EYE, detail.z);
    };
    const virtual = (event: Event) => {
      const detail = (event as CustomEvent<{ action: string; pressed: boolean }>).detail;
      if (detail.pressed) keys.current.add(detail.action);
      else keys.current.delete(detail.action);
    };
    window.addEventListener("keydown", down);
    window.addEventListener("keyup", up);
    window.addEventListener("imagina:teleport", teleport);
    window.addEventListener("imagina:virtual-key", virtual);
    return () => {
      window.removeEventListener("keydown", down);
      window.removeEventListener("keyup", up);
      window.removeEventListener("imagina:teleport", teleport);
      window.removeEventListener("imagina:virtual-key", virtual);
    };
  }, [camera]);

  useEffect(() => {
    const element = gl.domElement;
    camera.rotation.order = "YXZ";
    let dragging = false;
    let lastX = 0;
    let lastY = 0;
    const down = (event: PointerEvent) => {
      dragging = true;
      lastX = event.clientX;
      lastY = event.clientY;
      element.setPointerCapture(event.pointerId);
    };
    const move = (event: PointerEvent) => {
      if (!dragging) return;
      camera.rotation.y -= (event.clientX - lastX) * 0.0025;
      camera.rotation.x = THREE.MathUtils.clamp(
        camera.rotation.x - (event.clientY - lastY) * 0.0022,
        -1.1,
        1.1,
      );
      lastX = event.clientX;
      lastY = event.clientY;
    };
    const up = (event: PointerEvent) => {
      dragging = false;
      if (element.hasPointerCapture(event.pointerId)) element.releasePointerCapture(event.pointerId);
    };
    element.addEventListener("pointerdown", down);
    element.addEventListener("pointermove", move);
    element.addEventListener("pointerup", up);
    element.addEventListener("pointercancel", up);
    return () => {
      element.removeEventListener("pointerdown", down);
      element.removeEventListener("pointermove", move);
      element.removeEventListener("pointerup", up);
      element.removeEventListener("pointercancel", up);
    };
  }, [camera, gl]);

  useFrame((_, delta) => {
    listenerClock.current += delta;
    if (listenerClock.current > 0.1) {
      listenerClock.current = 0;
      camera.getWorldDirection(forward.current);
      window.dispatchEvent(
        new CustomEvent("imagina:listener", {
          detail: {
            x: camera.position.x,
            y: camera.position.y,
            z: camera.position.z,
            fx: forward.current.x,
            fz: forward.current.z,
          },
        }),
      );
    }
    nearClock.current += delta;
    if (nearClock.current > 0.2) {
      nearClock.current = 0;
      const nearest = nearestInteractive(camera.position.x, camera.position.z, interactive);
      if ((nearest?.key ?? null) !== nearKey.current) {
        nearKey.current = nearest?.key ?? null;
        window.dispatchEvent(new CustomEvent("imagina:near", { detail: nearest }));
      }
    }
    const held = keys.current;
    const lookStep = Math.min(delta, 0.05) * 1.4;
    if (held.has("lookleft")) camera.rotation.y += lookStep;
    if (held.has("lookright")) camera.rotation.y -= lookStep;
    if (held.has("lookup")) camera.rotation.x = Math.min(1.1, camera.rotation.x + lookStep);
    if (held.has("lookdown")) camera.rotation.x = Math.max(-1.1, camera.rotation.x - lookStep);
    const move =
      Number(held.has("w") || held.has("arrowup")) -
      Number(held.has("s") || held.has("arrowdown"));
    const strafe =
      Number(held.has("d") || held.has("arrowright")) -
      Number(held.has("a") || held.has("arrowleft"));
    if (!move && !strafe) return;
    const step = Math.min(delta, 0.05) * 2.6;
    camera.getWorldDirection(forward.current);
    forward.current.y = 0;
    forward.current.normalize();
    right.current.crossVectors(forward.current, camera.up).normalize();
    const dx = (forward.current.x * move + right.current.x * strafe) * step;
    const dz = (forward.current.z * move + right.current.z * strafe) * step;
    const nextX = THREE.MathUtils.clamp(camera.position.x + dx, -BOUND, BOUND);
    const nextZ = THREE.MathUtils.clamp(camera.position.z + dz, -BOUND, BOUND);
    if (!isBlocked(nextX, camera.position.z, obstacles)) camera.position.x = nextX;
    if (!isBlocked(camera.position.x, nextZ, obstacles)) camera.position.z = nextZ;
    camera.position.y = EYE;
  });
  return null;
}

function Stage({ world }: { world: World }) {
  const [nearKey, setNearKey] = useState<string | null>(null);
  const palette = useMemo(
    () => (world.palette.length >= 4 ? world.palette : ["#0b1020", "#1b2a4a", "#e8d9b0", "#7f8fa6"]),
    [world.palette],
  );
  const props = useMemo(
    () =>
      world.objects.map((object) => ({
        key: object.object_id,
        position: parsePosition(object.position),
        size: propSize(object.kind),
        scale: object.scale ?? 1,
        rotationDeg: object.rotation_deg ?? 0,
        color: object.kind === "window" ? palette[3] : object.kind === "wall" ? palette[1] : palette[2],
        kind: object.kind,
      })),
    [world.objects, palette],
  );
  const obstacles = useMemo(
    () =>
      props
        .filter((prop) => prop.kind !== "window" && prop.kind !== "light")
        .map((prop) => {
          const { halfX, halfZ } = rotatedHalfExtents(
            prop.size[0] * prop.scale,
            prop.size[2] * prop.scale,
            prop.rotationDeg,
          );
          return {
            x: prop.position[0],
            z: prop.position[2],
            halfX,
            halfZ,
          };
        }),
    [props],
  );
  const interactive = useMemo(
    () =>
      world.objects
        .filter((object) => object.interactive)
        .map((object) => {
          const position = parsePosition(object.position);
          return {
            key: object.object_id,
            label: object.label,
            kind: object.kind,
            prompt: object.interaction?.trim() ?? "",
            x: position[0],
            z: position[2],
          };
        }),
    [world.objects],
  );

  useEffect(() => {
    const onNear = (event: Event) => {
      const detail = (event as CustomEvent<{ key: string } | null>).detail;
      setNearKey(detail?.key ?? null);
    };
    window.addEventListener("imagina:near", onNear);
    return () => window.removeEventListener("imagina:near", onNear);
  }, []);

  return (
    <>
      <color attach="background" args={[palette[0]]} />
      <fog attach="fog" args={[palette[0], 8, 26]} />
      <ambientLight intensity={0.55} color={palette[3]} />
      <directionalLight position={[4, 7, 3]} intensity={1.1} color={palette[2]} />
      <pointLight position={[0, 4.5, -2]} intensity={18} distance={14} color={palette[2]} />
      <mesh rotation={[-Math.PI / 2, 0, 0]} receiveShadow>
        <planeGeometry args={[22, 22]} />
        <meshStandardMaterial color={palette[1]} roughness={0.85} metalness={0.05} />
      </mesh>
      <gridHelper args={[22, 22, palette[3], palette[3]]} position={[0, 0.01, 0]} />
      {props.map((prop) => (
        <mesh
          key={prop.key}
          position={prop.position}
          rotation={[0, (prop.rotationDeg * Math.PI) / 180, 0]}
          scale={prop.scale}
        >
          <boxGeometry args={prop.size} />
          <meshStandardMaterial
            color={prop.color}
            emissive={prop.key === nearKey ? palette[2] : "#000000"}
            emissiveIntensity={prop.key === nearKey ? 0.28 : 0}
            roughness={prop.kind === "window" ? 0.15 : 0.7}
            metalness={0.05}
            transparent={prop.kind === "window"}
            opacity={prop.kind === "window" ? 0.35 : 1}
          />
        </mesh>
      ))}
      <Walker obstacles={obstacles} interactive={interactive} />
    </>
  );
}

export default function WorldWalkthrough({ world }: { world: World }) {
  const [supported, setSupported] = useState<boolean | null>(null);

  useEffect(() => {
    const canvas = document.createElement("canvas");
    const available = Boolean(canvas.getContext("webgl2") || canvas.getContext("webgl"));
    const frame = requestAnimationFrame(() => setSupported(available));
    return () => cancelAnimationFrame(frame);
  }, []);

  if (supported === null) {
    return <div className="h-72 w-full animate-pulse rounded-xl bg-surface/40" aria-hidden="true" />;
  }
  if (!supported) {
    return (
      <div className="rounded-xl border border-surface-border p-6 text-sm text-foreground/55">
        This browser does not expose WebGL, so the walkthrough cannot render. The top-down
        specification view remains available.
      </div>
    );
  }

  return (
    <div className="h-72 w-full overflow-hidden rounded-xl border border-surface-border sm:h-96">
      <Canvas dpr={[1, 1.75]} camera={{ position: [0, EYE, 5.5], fov: 62, near: 0.1, far: 60 }}>
        <Stage world={world} />
      </Canvas>
    </div>
  );
}
