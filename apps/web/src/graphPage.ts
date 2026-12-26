// Match the API's offset/limit contract. A focused neighborhood is bounded
// rather than pageable; this helper is only used for the unfocused explorer.
export function pageOffset(input: string, pageSize: number, total: number) {
  const page = Number(input);
  return Number.isInteger(page) &&
    page >= 1 &&
    page <= Math.ceil(total / pageSize)
    ? (page - 1) * pageSize
    : null;
}
