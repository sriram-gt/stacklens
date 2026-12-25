export function distribution(values: Record<string, number>) {
  const colors = [
    "#5a9ff5",
    "#49c7ae",
    "#b090f5",
    "#e4b76e",
    "#ed8d92",
    "#6fb9c8",
    "#91a0b3",
  ];
  return Object.entries(values)
    .sort((a, b) => b[1] - a[1])
    .map(([name, value], i) => ({
      name,
      value,
      fill: colors[i % colors.length],
    }));
}
export function indexed(values: Record<string, number>) {
  return (values.analyzed || 0) + (values.indexed || 0) + (values.failed || 0);
}
