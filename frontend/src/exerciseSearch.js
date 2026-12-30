// Match domain.exercises._search without rewriting the text shown in either search box.
export function exerciseSearch(text) {
  const words = text.trim().split(/\s+/)
  return { term:words.slice(0, 5).join(' '), truncated:words.length > 5 }
}
