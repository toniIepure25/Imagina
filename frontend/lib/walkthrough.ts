export type WalkObstacle = { x: number; z: number; halfX: number; halfZ: number };

export type InteractiveProp = {
  key: string;
  label: string;
  kind: string;
  prompt?: string;
  x: number;
  z: number;
};

export function rotatedHalfExtents(
  width: number,
  depth: number,
  rotationDeg: number,
): { halfX: number; halfZ: number } {
  const angle = (rotationDeg * Math.PI) / 180;
  return {
    halfX: (Math.abs(Math.cos(angle)) * width + Math.abs(Math.sin(angle)) * depth) / 2,
    halfZ: (Math.abs(Math.sin(angle)) * width + Math.abs(Math.cos(angle)) * depth) / 2,
  };
}

export function isBlocked(x: number, z: number, obstacles: WalkObstacle[], radius = 0.4): boolean {
  return obstacles.some(
    (item) => Math.abs(x - item.x) < item.halfX + radius && Math.abs(z - item.z) < item.halfZ + radius,
  );
}

export function nearestInteractive(
  x: number,
  z: number,
  props: InteractiveProp[],
  radius = 2.4,
): InteractiveProp | null {
  let best: InteractiveProp | null = null;
  let bestDistance = radius * radius;
  for (const prop of props) {
    const distance = (x - prop.x) ** 2 + (z - prop.z) ** 2;
    if (distance <= bestDistance) {
      best = prop;
      bestDistance = distance;
    }
  }
  return best;
}
