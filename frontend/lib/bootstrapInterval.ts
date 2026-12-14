export function formatBootstrapInterval(
  ci95: number[] | null,
  intervalNote?: string,
): string {
  if (!ci95 || ci95.length < 2) {
    return "";
  }
  if (intervalNote) {
    return " (point interval; uncertainty not estimated)";
  }
  if (ci95[1] - ci95[0] < 0.001) {
    return " (95% bootstrap interval <0.001 wide)";
  }
  return ` (95% bootstrap ${ci95[0].toFixed(3)} to ${ci95[1].toFixed(3)})`;
}
