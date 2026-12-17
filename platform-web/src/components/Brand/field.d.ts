export function mountLake(
  canvas: HTMLCanvasElement,
  home?: boolean,
): {
  touch(u?: number, v?: number): void;
  setPaused(value: boolean): void;
  destroy(): void;
};
