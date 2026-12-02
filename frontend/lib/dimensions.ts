const LABELS: Record<string, string> = {
  mental_rotation: "Mental rotation",
  spatial_navigation: "Spatial navigation",
  scene_reconstruction: "Scene reconstruction",
  source_attribution: "Source attribution",
  temporal_stability: "Temporal stability",
  mental_transformation: "Mental transformation",
  object_manipulation: "Object manipulation",
  visual: "Visual imagery",
  spatial: "Spatial imagery",
  source_monitoring: "Source monitoring",
  metacognition: "Metacognition",
};

export const IMPLEMENTED_DIMENSIONS = [
  "mental_rotation",
  "spatial_navigation",
  "scene_reconstruction",
  "source_attribution",
  "temporal_stability",
  "mental_transformation",
  "object_manipulation",
] as const;

export function dimensionLabel(dimension: string): string {
  return LABELS[dimension] ?? dimension.replaceAll("_", " ");
}
